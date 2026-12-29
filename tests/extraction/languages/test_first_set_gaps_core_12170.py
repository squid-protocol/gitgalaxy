"""#12170: core-language forms the 2026-12-28 blind first sets found missing or wrongly counted.

Each is settled by its family's contract or by a dated ruling in signal_contracts.py. Families: thread_sleeps, ipc_rpc_bridges,
auth_middleware, ssr_boundaries, and the leftovers of inline_asm, lazy_evaluation and vectorized_math."""

import pytest

from tests.tools.family_planted_runner import run_snippet

WRAP = {
    "python": ("def f():\n", "\n", "    "),
    "javascript": ("function f() {\n", "\n}\n", "  "),
    "java": ("class A {\n  void f() {\n", "\n  }\n}\n", "    "),
    "c": ("void f(void) {\n", "\n}\n", "  "),
    "cpp": ("void f() {\n", "\n}\n", "  "),
    "csharp": ("class A {\n  void F() {\n", "\n  }\n}\n", "    "),
    "go": ("package a\n\nfunc f() {\n", "\n}\n", "\t"),
    "rust": ("fn f() {\n", "\n}\n", "    "),
    "ruby": ("def f\n", "\nend\n", "  "),
    "php": ("<?php\nfunction f() {\n", "\n}\n", "    "),
    "kotlin": ("fun f() {\n", "\n}\n", "    "),
    "swift": ("func f() {\n", "\n}\n", "    "),
}

FOUND: list[tuple[str, str, str]] = []
NOT_FOUND: list[tuple[str, str, str]] = []

FOUND += [
    ("python", "thread_sleeps", "s.enter(30, 1, refresh)"),
    ("javascript", "thread_sleeps", "scheduler.postTask(save, { priority: 'background', delay: 50 });"),
    ("java", "thread_sleeps", "boolean ok = lock.tryLock(2, TimeUnit.SECONDS);"),
    ("java", "thread_sleeps", "sleepUninterruptibly(Duration.ofMillis(5));"),
    ("c", "thread_sleeps", "clock_nanosleep(CLOCK_REALTIME, 0, &ts, NULL);"),
    ("c", "thread_sleeps", "pthread_rwlock_timedwrlock(&rw, &abs);"),
    ("c", "thread_sleeps", "WaitForSingleObject(h, 500);"),
    ("cpp", "thread_sleeps", "cv->wait_until(lk, deadline);"),
    ("cpp", "thread_sleeps", "timer_.expires_after(std::chrono::seconds(1));"),
    ("csharp", "thread_sleeps", "job.Wait(250);"),
    ("csharp", "thread_sleeps", "done.WaitOne(waitTimeout);"),
    ("csharp", "thread_sleeps", "var t = new Timer(Tick, null, 0, 100);"),
    ("go", "thread_sleeps", "idleTimer.Reset(wait)"),
    ("rust", "thread_sleeps", "let m = inbox.recv_timeout(limit);"),
    ("rust", "thread_sleeps", "let mut t = time::interval(period);"),
    ("ruby", "thread_sleeps", "@cond.wait(@lock, limit)"),
    ("ruby", "thread_sleeps", "worker.join(5)"),
    ("ruby", "thread_sleeps", "jobs.pop(timeout: 1)"),
    ("php", "thread_sleeps", "$loop->addPeriodicTimer(1.0, $tick);"),
    ("php", "thread_sleeps", "\\usleep(100);"),
    ("kotlin", "thread_sleeps", "gate.await(1, TimeUnit.SECONDS)"),
    ("kotlin", "thread_sleeps", "fixedRateTimer(period = 10L) { tick() }"),
    ("swift", "thread_sleeps", "_ = sem.wait(timeout: limit)"),
    ("swift", "thread_sleeps", "src.schedule(deadline: .now())"),
]
NOT_FOUND += [
    ("python", "thread_sleeps", "form.enter(name)"),
    ("javascript", "thread_sleeps", "scheduler.postTask(save);"),
    ("java", "thread_sleeps", "long delay = base * 2;"),
    ("java", "thread_sleeps", "boolean ok = lock.tryLock();"),
    ("c", "thread_sleeps", "int sleep = 3;"),
    ("c", "thread_sleeps", "WaitForSingleObject(h, INFINITE);"),
    ("cpp", "thread_sleeps", "cv.wait(lk);"),
    ("csharp", "thread_sleeps", "job.Wait();"),  # ruling 2026-12-11 (#8863)
    ("csharp", "thread_sleeps", "int delay = Next(delay, max);"),
    ("csharp", "thread_sleeps", "done.WaitOne(Timeout.Infinite);"),
    ("go", "thread_sleeps", "buf.Reset()"),
    ("rust", "thread_sleeps", "let d = Duration::from(raw);"),
    ("ruby", "thread_sleeps", "@cond.wait(@lock)"),
    ("ruby", "thread_sleeps", "jobs.pop(true)"),
    ("php", "thread_sleeps", "$sleep = 5;"),
    ("kotlin", "thread_sleeps", "yield()"),
    ("kotlin", "thread_sleeps", "val delay = 5L"),
    ("swift", "thread_sleeps", "sem.wait()"),
]


FOUND += [
    ("python", "ipc_rpc_bridges", "self.sock.sendall(frame)"),
    ("python", "ipc_rpc_bridges", "chan = grpc.aio.secure_channel(addr, creds)"),
    ("python", "ipc_rpc_bridges", "lib = ctypes.CDLL(path)"),
    ("javascript", "ipc_rpc_bridges", "webSocket.send(msg);"),
    ("javascript", "ipc_rpc_bridges", "const s = net.connect(port);"),
    ("javascript", "ipc_rpc_bridges", "ipcRenderer.send('ready');"),
    ("java", "ipc_rpc_bridges", "ServerSocket s = new ServerSocket(0);"),
    ("java", "ipc_rpc_bridges", 'System.loadLibrary("codec");'),
    ("java", "ipc_rpc_bridges", "ManagedChannel ch = ManagedChannelBuilder.forTarget(addr).build();"),
    ("c", "ipc_rpc_bridges", "sendto(fd, buf, n, 0, &to, tolen);"),
    ("c", "ipc_rpc_bridges", "if (vfork() == 0) run();"),
    ("c", "ipc_rpc_bridges", "msgsnd(q, &m, sizeof m, 0);"),
    ("cpp", "ipc_rpc_bridges", "::send(fd, buf.data(), buf.size(), MSG_NOSIGNAL);"),
    ("cpp", "ipc_rpc_bridges", "auto ch = grpc::CreateCustomChannel(addr, creds, args);"),
    ("cpp", "ipc_rpc_bridges", "env->CallStaticVoidMethod(cls, mid);"),
    ("csharp", "ipc_rpc_bridges", "var tcp = new TcpClient(host, 80);"),
    ("csharp", "ipc_rpc_bridges", "await udpClient.SendAsync(data);"),
    ("csharp", "ipc_rpc_bridges", "services.AddGrpcClient<Orders.OrdersClient>();"),
    ("go", "ipc_rpc_bridges", "c, err := jsonrpc.Dial(network, addr)"),
    ("go", "ipc_rpc_bridges", 'err = c.Call("Stock.Reserve", in, &out)'),
    ("go", "ipc_rpc_bridges", "rc := C.compress(dst, src)"),
    ("rust", "ipc_rpc_bridges", "let l = UnixListener::bind(path)?;"),
    ("rust", "ipc_rpc_bridges", "let rc = unsafe { libc::flock(fd, 2) };"),
    ("ruby", "ipc_rpc_bridges", "r, w = IO.pipe"),
    ("ruby", "ipc_rpc_bridges", "peer = DRbObject.new_with_uri(uri)"),
    ("php", "ipc_rpc_bridges", "socket_write($s, $buf);"),
    ("php", "ipc_rpc_bridges", "$c = new \\SoapClient($wsdl);"),
    ("kotlin", "ipc_rpc_bridges", "val s = Socket(host, 80)"),
    ("kotlin", "ipc_rpc_bridges", "val reg = LocateRegistry.getRegistry(host)"),
    ("swift", "ipc_rpc_bridges", "conn.send(content: data, completion: .idempotent)"),
    ("swift", "ipc_rpc_bridges", "let out = Pipe()"),
]
NOT_FOUND += [
    ("python", "ipc_rpc_bridges", "gen.send(None)"),
    ("javascript", "ipc_rpc_bridges", "res.send(page);"),
    ("java", "ipc_rpc_bridges", "producer.send(record);"),
    (
        "c",
        "ipc_rpc_bridges",
        "struct socket *so = p->accept;",
    ),  # the contract counts the invocation, not a type or a field
    ("c", "ipc_rpc_bridges", "ops->bind(self, addr);"),
    ("cpp", "ipc_rpc_bridges", "auto g = std::bind(f, a, b);"),
    ("cpp", "ipc_rpc_bridges", "node.accept(v); send(msg);"),
    ("csharp", "ipc_rpc_bridges", "await mediator.SendAsync(cmd);"),
    ("go", "ipc_rpc_bridges", "n := C.int(k)"),
    ("go", "ipc_rpc_bridges", "defer C.free(unsafe.Pointer(p))"),
    ("rust", "ipc_rpc_bridges", "let (tx, rx) = mpsc::channel();"),  # threads of one process
    ("ruby", "ipc_rpc_bridges", "obj.send(:name)"),
    ("php", "ipc_rpc_bridges", "$pdo->exec($sql);"),
    ("kotlin", "ipc_rpc_bridges", "channel.send(item)"),
    ("swift", "ipc_rpc_bridges", "subject.send(value)"),
]


FOUND += [
    ("python", "auth_middleware", "login(request, account)"),
    ("python", "auth_middleware", "data = jwt.decode(tok, key)"),
    ("python", "auth_middleware", 'cur.execute("REVOKE ALL ON t FROM u")'),
    ("javascript", "auth_middleware", "const c = await navigator.credentials.create(opts);"),
    ("javascript", "auth_middleware", "process.setuid(1000);"),
    ("java", "auth_middleware", "boolean same = passwordEncoder.matches(raw, stored);"),
    ("java", "auth_middleware", "if (request.isUserInRole(role)) go();"),
    ("java", "auth_middleware", "ctx.logout(); adminLoginContext.logout();"),
    ("c", "auth_middleware", "if (access(p, X_OK) != 0) return;"),
    ("c", "auth_middleware", "rc = initgroups(name, gid);"),
    ("cpp", "auth_middleware", "bool ok = argon2i_verify(enc, p, n) == 0;"),
    ("cpp", "auth_middleware", 'tx.exec("REVOKE ALL ON t FROM u");'),
    ("csharp", "auth_middleware", "var r = await signIn.PasswordSignInAsync(u, p, true, false);"),
    ("csharp", "auth_middleware", 'app.MapGet("/x", Get).RequireAuthorization();'),
    ("go", "auth_middleware", "tok, err := idVerifier.Verify(ctx, raw)"),
    ("go", "auth_middleware", "err := syscall.Setgid(gid)"),
    ("rust", "auth_middleware", "hasher.verify_password(pw, &hash).is_ok();"),
    ("rust", "auth_middleware", "let t = decode::<Claims>(&tok, &DecodingKey::from_secret(k), &v)?;"),
    ("ruby", "auth_middleware", "sign_in @user"),
    ("ruby", "auth_middleware", "authorize! :read, post"),
    ("ruby", "auth_middleware", "use Rack::Auth::Basic do |u, p|\n  true\nend"),
    ("php", "auth_middleware", "$this->denyAccessUnlessGranted('EDIT', $post);"),
    ("php", "auth_middleware", "auth()->login($u);"),
    ("php", "auth_middleware", "$ok = ldap_bind($c, $dn, $pw);"),
    ("kotlin", "auth_middleware", "val ctx = LoginContext(name, handler)"),
    ("kotlin", "auth_middleware", "http.addFilterBefore(JwtAuthFilter(), Next::class.java)"),
    ("swift", "auth_middleware", "let u = try request.auth.require(User.self)"),
    ("swift", "auth_middleware", "let g = app.grouped(User.guardMiddleware())"),
]
NOT_FOUND += [
    ("python", "auth_middleware", "blog.login(name)"),
    ("python", "auth_middleware", "tok = jwt.encode(data, key)"),
    ("python", "auth_middleware", "ok = os.access(p, os.F_OK)"),
    ("javascript", "auth_middleware", "const b = navigator.clipboard.readText();"),
    ("java", "auth_middleware", "boolean m = pattern.matcher(s).matches();"),
    ("java", "auth_middleware", "http.addFilterBefore(gzip, Next.class);"),
    ("c", "auth_middleware", "if (access(p, F_OK) == 0) return;"),
    ("cpp", "auth_middleware", 'tx.exec("SELECT 1");'),
    ("csharp", "auth_middleware", "bool ok = user.HasClaims;"),
    ("go", "auth_middleware", "err := c.Bind(&form)"),
    ("rust", "auth_middleware", "let v = base64::decode(raw)?;"),
    ("ruby", "auth_middleware", "def sign_in(user)\n  @u = user\nend"),
    ("php", "auth_middleware", "$ok = Hash::check($data, $path);"),
    ("php", "auth_middleware", "Route::middleware('throttle:60')->get('/', $h);"),
    ("kotlin", "auth_middleware", 'val t = "GRANT ALL"'),
    ("swift", "auth_middleware", "let g = app.grouped(LogMiddleware())"),
]


FOUND += [
    ("python", "ssr_boundaries", 'return render(request, "a.html")'),
    ("python", "ssr_boundaries", 'text = env.get_template("a.txt").render(x=1)'),
    ("javascript", "ssr_boundaries", "const html = renderToStaticMarkup(el);"),
    ("javascript", "ssr_boundaries", "response.render('home', { user });"),
    ("javascript", "ssr_boundaries", "const act = async () => {\n  'use server';\n  await save();\n};"),
    ("java", "ssr_boundaries", 'req.getRequestDispatcher("/a.jsp").include(req, res);'),
    ("java", "ssr_boundaries", 'ctx.render("home.jte", model);'),
    ("c", "ssr_boundaries", "FIOBJ page = fiobj_mustache_build(t, d);"),
    ("cpp", "ssr_boundaries", "out << inja::render(tpl, data);"),
    ("cpp", "ssr_boundaries", 'auto r = HttpResponse::newHttpViewResponse("A", d);'),
    ("csharp", "ssr_boundaries", "return PartialView(model);"),
    ("csharp", "ssr_boundaries", "app.MapRazorComponents<App>().AddInteractiveServerRenderMode();"),
    ("go", "ssr_boundaries", "err := pageTmpl.Execute(w, data)"),
    ("go", "ssr_boundaries", 'c.HTML(200, "a.tmpl", nil)'),
    ("rust", "ssr_boundaries", 'let t = Template::render("home", &ctx);'),
    ("rust", "ssr_boundaries", 'let s = engine.render("a/b.html", &ctx)?;'),
    ("ruby", "ssr_boundaries", "render :edit, status: 422"),
    ("ruby", "ssr_boundaries", 'html = render_to_string(partial: "row")'),
    ("ruby", "ssr_boundaries", "out = ERB.new(File.read(path)).result(binding)"),
    ("php", "ssr_boundaries", "return view('home');"),
    ("php", "ssr_boundaries", "$s = $this->twig->render($name, $vars);"),
    ("kotlin", "ssr_boundaries", 'val s = templateEngine.process("home", ctx)'),
    ("swift", "ssr_boundaries", 'req.view.render("home", ctx)'),
    ("c", "inline_asm", "__asm nop"),
    ("cpp", "inline_asm", "__asm mov eax, ebx"),
    ("javascript", "lazy_evaluation", "const g = function* () { step(); };"),
    ("javascript", "lazy_evaluation", "const o = {\n  *[Symbol.iterator]() {\n    go();\n  },\n};"),
    ("javascript", "lazy_evaluation", "class A {\n  static async *rows(db) {\n    go();\n  }\n}"),
]
NOT_FOUND += [
    ("python", "ssr_boundaries", "from django.http import HttpResponse"),
    ("python", "ssr_boundaries", "frame = render(scene)"),
    ("javascript", "ssr_boundaries", "import { renderToString } from 'react-dom/server';"),
    ("javascript", "ssr_boundaries", "view.render(scene);"),
    ("java", "ssr_boundaries", "Class<?> c = HttpServletRequest.class;"),
    ("java", "ssr_boundaries", 'img.render("plot.png");'),
    ("c", "ssr_boundaries", "render_frame(t, d);"),
    ("cpp", "ssr_boundaries", "scene.render(cam);"),
    ("csharp", "ssr_boundaries", "return Overview(model);"),
    ("go", "ssr_boundaries", "err := rootCmd.Execute()"),
    ("rust", "ssr_boundaries", "use askama::Template;"),
    ("ruby", "ssr_boundaries", "render json: data"),
    ("ruby", "ssr_boundaries", "future.result(5)"),
    ("php", "ssr_boundaries", "$img = $chart->render('png');"),
    ("kotlin", "ssr_boundaries", "scene.render(cam)"),
    ("swift", "ssr_boundaries", "scene.render(cam)"),
    ("c", "inline_asm", "int asm_count = 1;"),
    ("javascript", "lazy_evaluation", "scheduler.yield();"),
    ("javascript", "lazy_evaluation", "const area = w\n  * height(a);"),
    ("javascript", "vectorized_math", "const o = {\n  cross(a, b) {\n    return 1;\n  },\n};"),
]


def _count(lang: str, family: str, code: str) -> int:
    head, tail, indent = WRAP[lang]
    body = "\n".join(indent + line for line in code.split("\n"))
    return run_snippet(lang, family, head + body + tail) - run_snippet(lang, family, head + tail)


@pytest.mark.parametrize("lang, family, code", FOUND)
def test_found(lang, family, code):
    assert _count(lang, family, code) >= 1


@pytest.mark.parametrize("lang, family, code", NOT_FOUND)
def test_left_alone(lang, family, code):
    assert _count(lang, family, code) == 0
