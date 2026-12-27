"""#12170 follow-up: a lock being created is no site in dart / scala / groovy / objective-c, and removing an element is a write."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # CI runs plain `pytest`: the root is not on the path
from tests.tools.family_planted_runner import run_snippet  # noqa: E402

WRAP = {
    "php": "<?php\nfunction f() {\n  %s\n}\n",
    "python": "def f():\n    %s\n",
    "embedded_python": "def f():\n    %s\n",
    "dart": "void f() async {\n  %s\n}\n",
    "scala": "object A {\n  def f(): Unit = {\n    %s\n  }\n}\n",
    "groovy": "def f() {\n  %s\n}\n",
    "objective-c": "void f(void) {\n  %s\n}\n",
}
CASES = [
    ("php", "unset($a[$k]);", {"cleanup": 0, "state_mutation": 1}),
    ("php", "unset($this->items[$k]);", {"cleanup": 0, "state_mutation": 1}),
    ("php", "unset($x);", {"cleanup": 1, "state_mutation": 0}),
    ("python", "del d[k]", {"cleanup": 0, "state_mutation": 1}),
    ("python", "del x", {"cleanup": 1, "state_mutation": 0}),
    ("python", "xs.remove(x)", {"cleanup": 0, "state_mutation": 1}),
    ("python", "os.remove(p)", {"cleanup": 1, "state_mutation": 0}),
    ("embedded_python", "del d[k]", {"cleanup": 0, "state_mutation": 1}),
    ("embedded_python", "del x", {"cleanup": 1, "state_mutation": 0}),
    ("embedded_python", "os.remove(p)", {"cleanup": 1, "state_mutation": 0}),
    ("dart", "final m = Mutex();", {"sync_locks": 0}),
    ("dart", "final c = Completer<void>();", {"sync_locks": 0}),
    ("dart", "await _lock.synchronized(() => save());", {"sync_locks": 1}),
    ("dart", "await mutex.acquire();", {"sync_locks": 1}),
    ("scala", "val l = new ReentrantLock()", {"sync_locks": 0}),
    ("scala", "this.synchronized { n += 1 }", {"sync_locks": 1}),
    ("scala", "lock.lock(); lock.unlock()", {"sync_locks": 2}),
    ("groovy", "def l = new ReentrantLock()", {"sync_locks": 0}),
    ("groovy", "synchronized (this) { n++ }", {"sync_locks": 1}),
    ("groovy", "lock.lock()", {"sync_locks": 1}),
    ("objective-c", "NSLock *l = [[NSLock alloc] init];", {"sync_locks": 0}),
    ("objective-c", "[self.lock lock]; [self.lock unlock];", {"sync_locks": 2}),
    ("objective-c", "dispatch_semaphore_signal(sem);", {"sync_locks": 1}),
    ("objective-c", "@synchronized(self) { n++; }", {"sync_locks": 1}),
]


@pytest.mark.parametrize(("lang", "code", "expected"), CASES, ids=[f"{lang}-{code}" for lang, code, _ in CASES])
def test_leftover(lang: str, code: str, expected: dict[str, int]) -> None:
    assert {family: run_snippet(lang, family, WRAP[lang] % code) for family in expected} == expected
