"""
#11125: `coding_analysis` adds alias and typed-value hits (`python_import_aliases.alias_hits`, `go_bound_calls.extra_hits`)
after the rule's own, and the per-function step bisects each family's list. An unsorted list gave hits to the wrong
function. The class is every family and every language fed late hits.
"""

import pytest

from gitgalaxy.core import go_bound_calls, python_import_aliases
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

# Three functions; `zzN` marks a line no rule reads, so a stubbed hit there is the only one the stub adds.
_STUB_CODE = {
    "python": "def a():\n    zz0\n\n\ndef b():\n    zz1\n\n\ndef c():\n    zz2\n",
    "go": "package p\n\nfunc a() {\n\tzz0\n}\n\nfunc b() {\n\tzz1\n}\n\nfunc c() {\n\tzz2\n}\n",
}
_LATE = {"python": (python_import_aliases, "alias_hits"), "go": (go_bound_calls, "extra_hits")}


def _vectors(lang: str, code: str) -> dict[str, dict[str, int]]:
    result = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    return {f["name"]: f["hit_vector"] for f in result["functions"]}


@pytest.mark.parametrize("lang", sorted(_STUB_CODE))
def test_every_family_fed_late_hits_counts_in_its_own_function(lang, monkeypatch):
    code = _STUB_CODE[lang]
    families = sorted(StructuralExtractor(lang, LANGUAGE_DEFINITIONS).coding_analysis([(lang, code, 0)])[0])
    plain = _vectors(lang, code)
    # one hit in `a`, two in `b`, none in `c`, handed over last-function first
    spans = [(at, at + 1) for at in (code.index("zz1") + 1, code.index("zz1"), code.index("zz0"))]
    module, name = _LATE[lang]
    monkeypatch.setattr(module, name, lambda *_args: {fam: list(spans) for fam in families})

    maps = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).coding_analysis([(lang, code, 0)])[2]
    assert [fam for fam, hits in maps[0].items() if hits != sorted(hits)] == []

    late = _vectors(lang, code)
    for func, added in (("a", 1), ("b", 2), ("c", 0)):
        wrong = {
            fam: (late[func].get(fam, 0) - plain[func].get(fam, 0))
            for fam in families
            if late[func].get(fam, 0) - plain[func].get(fam, 0) != added
        }
        assert wrong == {}, f"{lang} {func}: expected +{added} in every family"


def test_go_test_sites_stay_in_their_function():
    code = (
        'package p\n\nimport (\n\t"testing"\n\n\t"github.com/stretchr/testify/assert"\n)\n\n'
        'func TestA(t *testing.T) {\n\tt.Fatalf("x")\n}\n\n'
        "func TestB(t *testing.T) {\n\tassert.Equal(t, 1, 1)\n\tassert.Equal(t, 2, 2)\n}\n"
    )
    vectors = _vectors("go", code)
    assert (vectors["TestA"].get("test"), vectors["TestB"].get("test")) == (2, 3)


def test_python_aliased_calls_stay_in_their_function():
    code = (
        "from time import sleep as nap\nimport time\n\n\n"
        "def a():\n    time.sleep(1)\n\n\n"
        "def b():\n    nap(1)\n    nap(2)\n\n\n"
        "def c():\n    time.sleep(1)\n"
    )
    vectors = _vectors("python", code)
    assert [vectors[f].get("thread_sleeps", 0) for f in "abc"] == [1, 2, 1]
