# ruff: noqa: S101
"""#12226 memory_scraping, Python: every way the language puts the path of a process's memory image together.

Planted cases through the real Prism + StructuralExtractor pipeline. The construct is `/proc/<pid>/mem` and one
thread's `/proc/<pid>/task/<tid>/mem` (proc(5)); the construction forms are literals and placeholders, `+`,
`os.path.join` / `posixpath.join` / `"/".join`, and the pathlib classes.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from _timing import assert_scales_linearly  # type: ignore

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
_EXTRACTOR = StructuralExtractor("python", LANGUAGE_DEFINITIONS)


def _count(code: str) -> int:
    """The family's count through the real Prism + StructuralExtractor pipeline."""
    streams = _PRISM.split_streams(code, "python")
    res = _EXTRACTOR.splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=code
    )
    return int((res.get("equations") or {}).get("memory_scraping", 0))


PLANTS = [
    # one literal
    'open(f"/proc/{pid}/task/{tid}/mem", "rb")',
    'open("/proc/%d/task/%d/mem" % (pid, tid))',
    'open(f"/proc/{pid}/task/1/mem")',
    'open("/proc/%i/mem" % pid)',
    'open("/proc/%(pid)s/mem" % args)',
    # `+`
    'p = "/proc/" + self.pid + "/mem"',
    'p = "/proc/" + pids[0] + "/mem"',
    'p = b"/proc/" + pid + b"/mem"',
    'p = "/proc/" + str(pid) + "/task/" + str(tid) + "/mem"',
    'p = f"/proc/{pid}" + "/mem"',
    'p = "/proc/%d" % pid + "/mem"',
    # a process directory built in the literal, then joined
    'p = os.path.join("/proc/%d" % pid, "mem")',
    'p = os.path.join("/proc/{}".format(pid), "mem")',
    'p = os.path.join("/proc/" + str(pid), "mem")',
    'p = Path("/proc/%d" % pid) / "mem"',
    'p = Path(f"/proc/{pid}").joinpath("mem")',
    # segment by segment
    'p = os.path.join("/proc", str(pid), "task", str(tid), "mem")',
    'p = os.path.join("/", "proc", str(pid), "mem")',
    'p = os.path.join("/proc", f"{pid}/mem")',
    'p = posixpath.join("/proc", pid, "mem")',
    'p = "/".join(["/proc", str(pid), "mem"])',
    'p = "/".join(("", "proc", str(pid), "mem"))',
    'p = Path("/proc") / f"{pid}/mem"',
    'p = Path("/proc") / str(pid) / "task" / str(tid) / "mem"',
    'p = Path("/", "proc", str(pid), "mem")',
    'p = Path("/") / "proc" / str(pid) / "mem"',
    'p = Path("/proc").joinpath(str(pid)).joinpath("mem")',
    'p = PurePosixPath("/proc", pid, "mem")',
    'p = os.path.join(\n    "/proc",\n    str(pid),\n    "mem",\n)',
]

FAKE_OUTS = [
    'open("/proc/meminfo")',
    'p = "/proc/%d/maps" % pid',
    'p = os.path.join("/proc", pid, "task", tid, "status")',
    'p = os.path.join("/proc", pid, "mem.log")',
    'p = Path("/proc") / pid / "memory"',
    'p = "/".join(["/proc", "mem"])',
    'p = os.path.join("/data", pid, "mem")',
    # the process's own image
    'p = os.path.join("/proc", "thread-self", "mem")',
    'p = os.path.join("/proc", "self/mem")',
    'p = os.path.join("/proc/self", "mem")',
    'open(f"/proc/self/task/{tid}/mem")',
    'p = "/proc/self/task/" + str(tid) + "/mem"',
    'p = Path("/proc") / "self" / "task" / tid / "mem"',
    # a mention
    "# reads /proc/{pid}/mem",
]


@pytest.mark.parametrize("code", PLANTS)
def test_plant(code: str) -> None:
    assert _count(code + "\n") == 1


@pytest.mark.parametrize("code", FAKE_OUTS)
def test_fake_out(code: str) -> None:
    assert _count(code + "\n") == 0


@pytest.mark.parametrize(
    "unit",
    [
        'join( "/proc" , ',
        'Path(("/proc", ',
        "'/proc/' + a(b())",
        "a(), ",
        "/proc/",
        '"/proc/" + ',
    ],
)
def test_rule_scales_linearly(unit: str) -> None:
    rule = LANGUAGE_DEFINITIONS["python"]["rules"]["memory_scraping"]
    head = 'os.path.join("/proc", '
    assert_scales_linearly(lambda n: rule.findall(head + unit * n), 20_000, 80_000, what=unit)
