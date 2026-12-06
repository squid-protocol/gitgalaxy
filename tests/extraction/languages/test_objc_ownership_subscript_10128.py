"""
#10128: two more Objective-C `calls_out` false calls, members of the selector / `__typeof` class.

* An ownership or storage word before `__typeof` (`__weak __typeof(self) w = self;`) is no call: blanking `__typeof`
  alone left `__weak (`.
* A later selector keyword after a SUBSCRIPT argument (`setValue:h[k] forHTTPHeaderField:k`) is no second call, while
  a subscripted receiver (`[arr[0] foo:1]`) still has its selector.

Driven through `StructuralExtractor.splice()`, the path a scan takes.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_EXTRACTION_DIR = str(Path(__file__).resolve().parent.parent)
if _EXTRACTION_DIR not in sys.path:
    sys.path.insert(0, _EXTRACTION_DIR)

from _extraction_harness import assert_redos_immune  # noqa: E402 # type: ignore


def _calls(body: str) -> list[str]:
    code = f"@implementation Thing\n- (void)run\n{{\n{body}\n}}\n@end\n"
    functions = StructuralExtractor("objective-c", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return next(f for f in functions if f["name"] == "run")["calls_out_to"]


@pytest.mark.parametrize(
    "body, expected",
    [
        ("__weak __typeof(self)weakSelf = self; go();", ["go"]),
        ("__strong __typeof__(weakSelf) s = weakSelf;", []),
        ("__block __unsafe_unretained __typeof(x) y = x;", []),
        ("__weak_helper(x);", ["__weak_helper"]),
        ("[request setValue:headers[h] forHTTPHeaderField:h];", ["setValue"]),
        ("[self readData:d intoBuffer:&buf[n] maxLength:(len - n)];", ["readData"]),
        ("[x a:o.items[i][j] forKey:k];", ["a"]),
        ("[arr[0] foo:1];", ["foo"]),
        ("x = [m[0] foo];", ["foo"]),
        ("[[x y] z:1];", ["y", "z"]),
    ],
)
def test_calls(body, expected):
    assert _calls(body) == expected


def test_redos_immune():
    pat = LANGUAGE_DEFINITIONS["objective-c"]["rules"]["_calls_out_masked_blocks"]
    for payload in (": a" + "[x" * 400, ": a" + "[x] " * 400, "__weak " * 400, ": a" + "[" + "[a " * 400):
        assert_redos_immune(pat, payload)
