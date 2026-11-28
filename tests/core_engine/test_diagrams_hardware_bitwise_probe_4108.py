# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# ==============================================================================
"""#4108: fixture probe of three thin signals no earlier slice covered.

Docs: Diagrams (`lit_diagrams`, markdown fences), Hardware / Serial Access (`hardware_bridge`, import-anchored)
and Security: Bitwise / Crypto-Style Math (`bitwise_ops`, SecurityLens). Each has fire cases and near-miss controls
that must stay at zero, plus a ReDoS control.
"""

import pytest
from _timing import assert_cpu_below

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.security.security_lens import SecurityLens
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LENS = SecurityLens()

DIAGRAM_FIRES = {
    "mermaid": "```mermaid\ngraph TD\n```\n",
    "plantuml": "```plantuml\n@startuml\n```\n",
    "tilde_fence": "~~~mermaid\ngraph TD\n~~~\n",
    "pandoc_brace": "```{.plantuml}\n@startuml\n```\n",
    "indented_info_space": "``` mermaid\ngraph TD\n```\n",
    "in_blockquote": "> ```mermaid\n> graph TD\n> ```\n",
}
DIAGRAM_QUIET = {
    "python_fence": "```python\nx = 1\n```\n",
    "mermaid_prose": "We draw it with mermaid in the docs.\n",
    "mermaid_prefix_word": "```mermaidish\nx\n```\n",
    "four_space_indent": "    ```mermaid\n    graph TD\n",
}

HW_FIRES = {
    "py_serial": ("python", "import serial\n"),
    "py_pyserial_from": ("python", "from serial import Serial\n"),
    "py_usb": ("python", "import usb.core\n"),
    "py_smbus2": ("python", "import smbus2\n"),
    "py_gpiozero": ("python", "from gpiozero import LED\n"),
    "js_serialport": ("javascript", "const sp = require('serialport');\n"),
    "js_scoped_serialport": ("javascript", "import { SerialPort } from '@serialport/stream';\n"),
    "ts_usb": ("typescript", "import usb from 'usb';\n"),
}
HW_QUIET = {
    "py_serializer": ("python", "import serializers\n"),
    "py_comment": ("python", "# import serial\n"),
    "py_string": ("python", 's = "import serial"\n'),
    "py_attr_name": ("python", "x = self.serial\n"),
    "js_serializer": ("javascript", "const s = require('serializer');\n"),
}

BITWISE_FIRES = [
    "s[i] ^= 0x5c; s[j] ^= 0x36; s[k] ^= 1; ",
    "s[i] ^ 0x5c; s[j] ^ 7; s[k] ^ n; ",
]
# Engine gap, not fixed in this probe slice: the first alternative repeats `\w+ ^ \w+ ` pairs with no `^` between
# pairs, so a real chain `h = a ^ b ^ c ^ d` reads 0 (only pair-adjacent `a ^ b c ^ d` matches).
BITWISE_CHAIN_GAP = ["h = a ^ b ^ c\n", "x = k ^ s ^ t ^ u\n"]
BITWISE_QUIET = [
    "h = a ^ b\n",
    "y = a + b + c\n",
    "if (a ^ b) { go(); }\n",
    "s[i] ^= 0x5c;\n",
    "// plain text with ^ carets\n",
]


def _count(lang, text, key):
    counts, *_ = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).coding_analysis([(lang, text, 0)])
    return counts[key]


def _bitwise(text):
    return _LENS.scan_content(text)["counts"].get("bitwise_ops", 0)


@pytest.mark.parametrize("text", list(DIAGRAM_FIRES.values()), ids=list(DIAGRAM_FIRES))
def test_diagram_fences_fire(text):
    assert _count("markdown", text, "lit_diagrams") == 1, text


@pytest.mark.parametrize("text", list(DIAGRAM_QUIET.values()), ids=list(DIAGRAM_QUIET))
def test_diagram_near_misses_stay_quiet(text):
    assert _count("markdown", text, "lit_diagrams") == 0, text


@pytest.mark.parametrize("lang,text", list(HW_FIRES.values()), ids=list(HW_FIRES))
def test_hardware_imports_fire(lang, text):
    assert _count(lang, text, "hardware_bridge") == 1, text


@pytest.mark.parametrize("lang,text", list(HW_QUIET.values()), ids=list(HW_QUIET))
def test_hardware_near_misses_stay_quiet(lang, text):
    assert _count(lang, text, "hardware_bridge") == 0, text


@pytest.mark.parametrize("text", BITWISE_FIRES)
def test_bitwise_chains_fire(text):
    assert _bitwise(text) >= 1, text


@pytest.mark.xfail(
    strict=True, reason="#4108: the XOR-chain alternative cannot match a real chain (see BITWISE_CHAIN_GAP)"
)
@pytest.mark.parametrize("text", BITWISE_CHAIN_GAP)
def test_bitwise_xor_chain_gap(text):
    assert _bitwise(text) >= 1, text


@pytest.mark.parametrize("text", BITWISE_QUIET)
def test_bitwise_near_misses_stay_quiet(text):
    assert _bitwise(text) == 0, text


def test_redos_immune():
    md = "```" + " " * 4000 + "\n" + "> " * 3000 + "```mermaid" * 500 + "\n"
    py = "import " + "serial." * 3000 + "\n" + "from " + "usb " * 3000 + "\n"
    bw = "x = " + "a ^ " * 5000 + "\n" + "s[i] ^= 1; " * 5000 + "\n"
    assert_cpu_below(lambda: _count("markdown", md, "lit_diagrams"), 5.0, what="diagram fence probe")
    assert_cpu_below(lambda: _count("python", py, "hardware_bridge"), 5.0, what="hardware import probe")
    assert_cpu_below(lambda: _bitwise(bw), 5.0, what="bitwise chain probe")
