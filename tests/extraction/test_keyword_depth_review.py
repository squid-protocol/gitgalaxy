"""Review findings on #12170: near-misses and lost forms an independent reviewer proved on real code. (language, family, count, code)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # CI runs plain `pytest`: the root is not on the path
from tests.tools.family_planted_runner import run_snippet  # noqa: E402

FN = {
    "c": "void f(void) {\n  %s\n}\n",
    "cpp": "void f() {\n  %s\n}\n",
    "csharp": "class A {\n  async Task F() {\n    %s\n  }\n}\n",
    "rust": "fn f() {\n    %s\n}\n",
    "java": "class A {\n  void f() {\n    %s\n  }\n}\n",
    "go": "package p\n\nfunc f() {\n\t%s\n}\n",
    "ruby": "def f\n  %s\nend\n",
    "php": "<?php\nfunction f() {\n  %s\n}\n",
    "swift": "func f() {\n  %s\n}\n",
    "kotlin": "fun f() {\n  %s\n}\n",
}
IN_FUNCTION = [
    ("cpp", "cleanup", 0, "list.remove(item);"),
    ("cpp", "cleanup", 0, 'settings->remove("key");'),
    ("cpp", "cleanup", 1, "remove(path.c_str());"),
    ("c", "cleanup", 1, "return foo_free(p);"),
    ("c", "cleanup", 0, "if (pc_is_free(pc)) x = 1;"),
    ("c", "sync_locks", 0, "spin_lock_init(&p->lock);"),
    ("csharp", "sync_locks", 0, "await task.WaitAsync(TimeSpan.FromSeconds(5));"),
    ("csharp", "sync_locks", 1, "await _semaphore.WaitAsync();"),
    ("csharp", "sync_locks", 0, "Marshal.Release(ptr);"),
    ("csharp", "sync_locks", 1, "Interlocked.Exchange<object?>(ref _x, null);"),
    ("csharp", "sync_locks", 2, "spinLock.Enter(ref t); spinLock.Exit();"),
    ("rust", "sync_locks", 0, "unsafe { ptr.read() };"),
    ("rust", "sync_locks", 0, "b.write()?;"),
    ("rust", "sync_locks", 1, "let r = registry.read();"),
    ("java", "sync_locks", 0, "Awaitility.await().atMost(5, SECONDS).until(() -> done);"),
    ("go", "sync_locks", 0, "if ws.Signal() == syscall.SIGPIPE {\n\t}"),
    ("go", "sync_locks", 1, "c.Signal()"),
    ("cpp", "sync_locks", 2, "mu_.Lock(); mu_.Unlock();"),
    ("cpp", "sync_locks", 1, "mutex_lock l(mu_);"),
    ("cpp", "sync_locks", 1, "LOCK(cs_main);"),
    ("cpp", "sync_locks", 1, "Lock lock(&s->mtx);"),
    ("cpp", "sync_locks", 1, "Lock<MutexSys> lock(g_mutex);"),
    ("rust", "sync_locks", 1, "semaphore.release(4);"),
    ("ruby", "sync_locks", 1, "order.lock!"),
    ("php", "cleanup", 1, "self::cleanup();"),
    ("go", "cleanup", 1, "defer srv.Shutdown(ctx)"),
    ("go", "cleanup", 1, "defer conn.CloseWrite()"),
    ("go", "cleanup", 1, "defer func() { _ = srv.Shutdown(ctx) }()"),
    ("swift", "cleanup", 1, "defer { if fd >= 0 { close(fd) } }"),
    ("swift", "cleanup", 1, "defer { app.shutdown() }"),
    ("swift", "cleanup", 1, "defer { rmdir(p) }"),
    ("swift", "cleanup", 1, "defer { isBusy = false }"),
    ("swift", "sync_locks", 2, "lock.lock(whenValue: 1); lock.unlock(withValue: 0)"),
    ("swift", "sync_locks", 1, "if condition.lock(whenValue: 1, timeoutSeconds: 1) { }"),
    ("swift", "sync_locks", 1, "guard lock.lock(before: deadline) else { return }"),
    ("swift", "sync_locks", 0, "door.lock(code: 4)"),
    ("go", "test_skip", 1, 'Skip("needs a cluster")'),
    ("go", "test_skip", 1, 'b.Skip("not possible")'),
]
WHOLE_FILE = [
    ("cpp", "cleanup", 0, "void Widget::destroy() {\n}\n"),
    ("cpp", "cleanup", 0, "bool Set::remove(const void *Key) {\n}\n"),
    ("cpp", "cleanup", 0, "class A {\n  virtual Error remove(String p) = 0;\n};\n"),
    ("c", "cleanup", 0, "void\tfoo_free(struct foo *);\n"),
    ("c", "cleanup", 0, "CURLMcode curl_multi_cleanup(CURLM *multi_handle);\n"),
    ("c", "cleanup", 0, "static void __exit foo_cleanup(void)\n{\n}\n"),
    ("c", "sync_locks", 0, "static inline int\tatomic_add_return(int i, atomic_t *v)\n{\n}\n"),
    ("cpp", "sync_locks", 0, "class unique_lock {\n};\n"),
    ("javascript", "cleanup", 0, "class A {\n  close(fd) {\n    return fd;\n  }\n}\n"),
    ("typescript", "cleanup", 0, "class A {\n  close(fd: number): void {\n  }\n}\n"),
    ("typescript", "cleanup", 1, "function f() {\n  conn.close(cb);\n}\n"),
    ("go", "test_skip", 0, "package p\n\nfunc (d *Decbuf) Skip(l int) {\n}\n"),
    ("typescript", "sync_locks", 1, "function f() {\n  return mutex.locked(async () => {\n    run();\n  });\n}\n"),
    ("typescript", "sync_locks", 1, "function f() {\n  return this.semaphore.locked(async () => run());\n}\n"),
    ("javascript", "sync_locks", 0, "function f() {\n  return mutex.locked();\n}\n"),
    ("javascript", "sync_locks", 0, "function f() {\n  return stream.locked;\n}\n"),
    ("javascript", "sync_locks", 1, "function f() {\n  return ok ? lock.release() : null;\n}\n"),
    ("kotlin", "sync_locks", 0, "class A {\n  fun notify() {\n  }\n}\n"),
]


@pytest.mark.parametrize(("lang", "family", "count", "code"), IN_FUNCTION)
def test_site_in_a_function(lang, family, count, code):
    assert run_snippet(lang, family, FN[lang] % code) == count


@pytest.mark.parametrize(("lang", "family", "count", "code"), WHOLE_FILE)
def test_declaration_is_no_site(lang, family, count, code):
    assert run_snippet(lang, family, code) == count
