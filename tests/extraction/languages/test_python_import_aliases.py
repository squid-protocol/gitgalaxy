# ruff: noqa: S101
"""#9590: python calls through a name an import bound count in regex_execution / thread_sleeps / io."""

import os
import sys
import textwrap

import pytest

_TOOLS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "tools")
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

from family_planted_runner import run_snippet  # noqa: E402


def _n(family: str, code: str) -> int:
    return run_snippet("python", family, textwrap.dedent(code).lstrip("\n"))


@pytest.mark.parametrize(
    "family,code,k",
    [
        # the issue's snippet, one family each
        ("thread_sleeps", "from time import sleep as nap\n\ndef rest():\n    nap(1)\n", 1),
        ("regex_execution", "from re import sub as resub\n\ndef f(s):\n    return resub(r'a', 'b', s)\n", 1),
        ("io", "import urllib.request as ur\n\ndef f(u):\n    return ur.urlopen(u)\n", 1),
        # module alias
        ("regex_execution", "import re as r\n\ndef f(s):\n    return r.sub('a', 'b', s)\n", 1),
        ("thread_sleeps", "import asyncio as aio\n\nasync def f():\n    await aio.sleep(1)\n", 1),
        # unaliased from-import of a bare name the qualified rule never saw
        ("regex_execution", "from re import findall\n\ndef f(s):\n    return findall('a', s)\n", 1),
        # from-import of a submodule, parenthesised list, two names
        ("io", "from urllib import request as rq\n\ndef f(u):\n    return rq.urlopen(u)\n", 1),
        (
            "regex_execution",
            "from re import (\n    sub as a,\n    split as b,\n)\n\ndef f(s):\n    a('x', 'y', s)\n    return b(',', s)\n",
            2,
        ),
        ("io", "import requests as rq\n\ndef f(u):\n    return rq.get(u)\n", 1),
        ("io", "from requests import get as fetch\n\ndef f(u):\n    return fetch(u)\n", 1),
        # already counted by the family's own rule: no double count
        ("thread_sleeps", "import time as t\n\ndef f():\n    t.sleep(1)\n", 1),
        ("thread_sleeps", "from time import sleep\n\ndef f():\n    sleep(1)\n", 1),
        ("regex_execution", "import re\n\ndef f(s):\n    return re.sub('a', 'b', s)\n", 1),
    ],
)
def test_aliased_call_counts(family, code, k):
    assert _n(family, code) == k


@pytest.mark.parametrize(
    "family,code",
    [
        # bound but never called
        ("thread_sleeps", "from time import sleep as nap\n\nx = 1\n"),
        # same local name, not a target module
        ("regex_execution", "from mylib import sub as resub\n\ndef f(s):\n    return resub(s)\n"),
        ("thread_sleeps", "from mylib import sleep as nap\n\ndef f():\n    nap(1)\n"),
        # attribute of another object, not the bound name
        ("thread_sleeps", "from time import sleep as nap\n\ndef f(o):\n    o.nap(1)\n"),
        # a name the file defines itself
        ("thread_sleeps", "from time import sleep as nap\n\ndef nap(n):\n    return n\n\nx = nap(1)\n"),
        # a string and a comment
        ("thread_sleeps", "from time import sleep as nap\n\ndef f():\n    s = 'nap(1)'\n    # nap(2)\n"),
        # a from-imported sqlalchemy name is not an I/O call
        ("io", "from sqlalchemy import select as sel\n\ndef f():\n    return sel(1)\n"),
        # an `import sqlalchemy as sa` expression builder is not an I/O call
        ("io", "import sqlalchemy as sa\n\ndef f():\n    return sa.JSON()\n"),
        # pathlib is a value builder, not an I/O call
        ("io", "from pathlib import Path as P\n\ndef f(p):\n    return P(p)\n"),
        # a non-target member of a target module
        ("io", "import urllib.parse as up\n\ndef f(u):\n    return up.quote(u)\n"),
    ],
)
def test_not_counted(family, code):
    assert _n(family, code) == 0
