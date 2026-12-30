"""#11127: one extractor scans every file of a language, so a unit's self-call must not reach the next file."""

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_CALLS_ITSELF = "class A {\n    public bool Equals(int x, int y) {\n        return Equals(x);\n    }\n}\n"
_CALLS_NOTHING = "class B {\n    public bool Equals(int other) {\n        return other == 0;\n    }\n}\n"


def _calls(extractor: StructuralExtractor, source: str) -> list[list[str]]:
    streams = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(source, "csharp")
    result = extractor.splice(streams["code_stream"], streams["comment_stream"], raw_content=source)
    return [sorted(f.get("calls_out_to") or []) for f in result["functions"] if f["name"] == "Equals"]


def test_a_self_call_is_not_carried_to_the_next_file():
    extractor = StructuralExtractor("csharp", LANGUAGE_DEFINITIONS)
    assert _calls(extractor, _CALLS_ITSELF) == [["Equals"]]
    assert _calls(extractor, _CALLS_NOTHING) == [[]]
