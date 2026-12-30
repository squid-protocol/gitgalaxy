"""`high_risk_execution`: a kill or forced stop is read from what the receiver is, not from how it is spelled (#12189).

Run through the detector, so the `typed_receiver` scope filter is part of what is tested. The filler lines sit between
the binding and the call, as a real file's do."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

FAMILY = "high_risk_execution"
FILL = "".join(f"filler_{i} = {i}\n" for i in range(40))

PY_BOUND = [
    "import subprocess\nworker = subprocess.Popen(argv)\n#FILL\nworker.kill()\n",
    "from subprocess import Popen\nworker = Popen(argv)\n#FILL\nworker.terminate()\n",
    "with subprocess.Popen(argv) as worker:\n    worker.send_signal(SIGINT)\n",
    "with subprocess.Popen([tool, str(path)], env=env) as worker:\n    worker.kill()\n",
    "async def f():\n    worker = await asyncio.create_subprocess_exec('ls')\n    worker.kill()\n",
    "async def f():\n    worker = await asyncio.create_subprocess_shell(cmd)\n    worker.terminate()\n",
    "def stop(worker: subprocess.Popen):\n    worker.kill()\n",
    "def stop(worker: Optional[Popen]) -> None:\n    worker.terminate()\n",
    "worker = multiprocessing.Process(target=run)\nworker.terminate()\n",
    "class Pool:\n    def start(self):\n        self.worker = Popen(argv)\n#FILL\n    def stop(self):\n        self.worker.kill()\n",
    "class Job(multiprocessing.Process):\n    pass\n\njob = Job()\njob.terminate()\n",
    "if (worker := Popen(argv)):\n    worker.kill()\n",
]

PY_UNBOUND = [
    "x.kill()\n",
    "handle.abort()\n",
    "service.terminate()\n",
    "worker = Thread(target=run)\nworker.terminate()\n",
    "worker = make_worker()\nworker.kill()\n",
    "other.worker = Popen(argv)\nself.worker.kill()\n",
    "def kill(self):\n    pass\n",
]


def _count(lang: str, code: str) -> int:
    code = code.replace("#FILL\n", FILL)
    streams = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(code, lang)
    res = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=code
    )
    return int((res.get("equations") or {}).get(FAMILY, 0))


@pytest.mark.parametrize("lang", ["python", "embedded_python"])
@pytest.mark.parametrize("code", PY_BOUND)
def test_python_kill_on_a_bound_process(lang: str, code: str) -> None:
    without = "".join(
        line for line in code.splitlines(keepends=True) if not any(f".{m}(" in line for m in KILL_METHODS)
    )
    assert _count(lang, code) == _count(lang, without + "\n") + 1


KILL_METHODS = ("kill", "terminate", "send_signal")


@pytest.mark.parametrize("lang", ["python", "embedded_python"])
@pytest.mark.parametrize("code", PY_UNBOUND)
def test_python_unbound_receiver_is_left_alone(lang: str, code: str) -> None:
    kept = code.replace("Popen(argv)", "object()")
    assert _count(lang, kept) == 0


@pytest.mark.parametrize("lang", ["python", "embedded_python"])
@pytest.mark.parametrize(
    "code",
    [
        "proc.kill()\n",
        "self.proc.kill()\n",
        "my_proc.terminate()\n",
        "child2.send_signal(9)\n",
        "process_handle.kill()\n",
        "proc_obj.terminate()\n",
    ],
)
def test_python_process_named_receiver_needs_no_binding(lang: str, code: str) -> None:
    assert _count(lang, code) == 1


@pytest.mark.parametrize(
    "code",
    [
        "eval(src)\n",
        "subprocess.run(argv)\n",
        "os._exit(1)\n",
        "sys.exit(1)\n",
        "os.abort()\n",
        "os.system(cmd)\n",
        "pickle.loads(blob)\n",
        "exit(1)\n",
        "Popen(argv)\n",
        "shutil.rmtree(path)\n",
        "os.kill(pid, 9)\n",
        "runpy.run_path(p)\n",
        "importlib.reload(mod)\n",
        "os.setuid(0)\n",
    ],
)
def test_embedded_python_shares_the_python_vocabulary(code: str) -> None:
    assert _count("embedded_python", code) == _count("python", code) == 1


@pytest.mark.parametrize(
    "code", ["machine.reset()\n", "machine.deepsleep()\n", "machine.bootloader()\n", "machine.disable_irq()\n"]
)
def test_embedded_python_machine_calls(code: str) -> None:
    assert _count("embedded_python", code) == 1


def test_embedded_python_exit_name_alone_ends_nothing() -> None:
    assert _count("embedded_python", "leave = sys.exit\n") == 0


def _java(body: str) -> str:
    return "class A {\n" + body.replace("#FILL\n", "".join(f"  int f{i};\n" for i in range(40))) + "}\n"


@pytest.mark.parametrize(
    "body",
    [
        "  private Thread worker;\n#FILL\n  void f() { worker.stop(); }\n",
        "  private Thread worker;\n#FILL\n  void f() { this.worker.suspend(); }\n",
        "  void f(Thread t2) { g(); }\n#FILL\n  void h(Thread t2) { t2.stop(); }\n",
        "  void f() { var t2 = new Thread(r); if (a) { b(); } t2.stop(); }\n",
        "  private java.lang.Thread worker;\n#FILL\n  void f() { worker.stop(); }\n",
        "  static class Pump extends Thread {}\n  private Pump pump;\n#FILL\n  void f() { pump.stop(); }\n",
    ],
)
def test_java_stop_on_a_declared_thread(body: str) -> None:
    assert _count("java", _java(body)) == 1


@pytest.mark.parametrize(
    "body",
    [
        "  private Service service;\n  void f() { service.stop(); }\n",
        "  void f() { timer.stop(); }\n",
        "  private Thread worker;\n  void f() { worker.stopQuietly(); other.stop(); }\n",
        '  private Thread worker;\n  void f() { String s = "worker.stop()"; }\n',
    ],
)
def test_java_stop_on_anything_else_is_left_alone(body: str) -> None:
    assert _count("java", _java(body)) == 0


@pytest.mark.parametrize(
    "body",
    [
        "  private Thread _worker;\n#FILL\n  void F() { _worker.Abort(); }\n",
        "  private Thread _worker;\n#FILL\n  void F() { this._worker.Suspend(); }\n",
        "  private Thread _worker;\n#FILL\n  void F() { _worker?.Abort(); }\n",
        "  void F() { var t2 = new Thread(Run); if (a) { B(); } t2.Abort(); }\n",
    ],
)
def test_csharp_abort_on_a_declared_thread(body: str) -> None:
    assert _count("csharp", _java(body)) == 1


@pytest.mark.parametrize(
    "body",
    [
        "  private Job job;\n  void F() { job.Abort(); }\n",
        "  void F() { transaction.Abort(); request?.Abort(); }\n",
        "  private Thread _worker;\n  void F() { other.Suspend(); }\n",
    ],
)
def test_csharp_abort_on_anything_else_is_left_alone(body: str) -> None:
    assert _count("csharp", _java(body)) == 0


def _tag(code: str) -> str:
    streams = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(code, "python")
    res = StructuralExtractor("python", LANGUAGE_DEFINITIONS).splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=code
    )
    return next(f["type_id"] for f in res["functions"] if f["name"] == "halt")


@pytest.mark.parametrize(
    ("code", "tag"),
    [
        ("def halt(worker):\n    worker.kill()\n", "standard"),
        ("worker = Popen(argv)\n\n\ndef halt():\n    worker.kill()\n", "high_risk_execution"),
        ("def halt():\n    proc.kill()\n", "high_risk_execution"),
    ],
)
def test_function_type_tag_follows_the_receiver_filter(code: str, tag: str) -> None:
    assert _tag(code) == tag
