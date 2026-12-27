"""Translation profiles for det_survey.py and det_port.py: the Java-likeness passes (#10728 idiomatic, #10696 companions,
structured / typed styles) chosen on the command line, so a whole estate can be surveyed and every case proven under
the same profile the published Java uses."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import det_port  # noqa: E402
import det_survey as ds  # noqa: E402


def test_survey_profile_maps_to_translate_options() -> None:
    prog = Path("/corpus/app/cbl/COBIL00C.cbl")
    # #10822: no profile is the product default (typed groups), which `program.translate` itself leaves off
    default = {"typed": True, "groups": True}
    assert ds.translate_options(prog, None) == default
    assert ds.translate_options(prog, {"style": "structured"}) == {**default, "style": "structured"}
    # --no-typed / --no-groups still turn it off
    assert ds.translate_options(prog, {"typed": False, "groups": False}) == {"typed": False, "groups": False}
    profile = {"style": "structured", "typed": True, "groups": True, "idiomatic": True, "emit_companions": True,
               "telemetry": {"COBIL00C": {"RT-NUM-PACKED-SIGN": 3}, "OTHER": {}}}  # fmt: skip
    assert ds.translate_options(prog, profile) == {
        "style": "structured",
        "typed": True,
        "groups": True,
        "idiomatic": True,
        "emit_companions": True,
        "telemetry_counts": {"RT-NUM-PACKED-SIGN": 3},
    }
    # no telemetry for the program: no exit-route evidence, so no counts (never an empty "nothing fired")
    assert "telemetry_counts" not in ds.translate_options(Path("/c/NOTSEEN.cbl"), profile)


def test_port_profile_kwargs_and_cache_key(monkeypatch) -> None:
    monkeypatch.setattr(det_port, "PROFILE", {})
    assert det_port.profile_kwargs("COBIL00C") == {}
    case = {"program": "COBIL00C", "corpus": "c"}
    plain = det_port.translate_key(case, "structured", True, True)
    monkeypatch.setattr(det_port, "PROFILE", {"idiomatic": True, "emit_companions": True,
                                              "telemetry": {"COBIL00C": {"RT-X": 0}}})  # fmt: skip
    assert det_port.profile_kwargs("cobil00c") == {"emit_companions": True, "idiomatic": True,
                                                   "telemetry_counts": {"RT-X": 0}}  # fmt: skip
    assert det_port.profile_kwargs("OTHER") == {"emit_companions": True, "idiomatic": True}
    # a profiled port is a different translation: it must not be served from the default port's cache entry
    assert det_port.translate_key(case, "structured", True, True) != plain


def test_survey_writes_companions_and_records_the_style(tmp_path: Path, monkeypatch) -> None:
    from gitgalaxy.tools.cobol_to_java.det import program as P

    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "TOY.cbl").write_text("       PROCEDURE DIVISION.\n           STOP RUN.\n", encoding="utf-8")
    project = tmp_path / "estate" / "project"
    project.mkdir(parents=True)
    seen: list[dict] = []
    dto = P.Result("class ToyServiceRecords {}\n", "ToyServiceRecords", {"companion": "records", "for": "ToyService"})
    res = P.Result("class ToyService {}\n", "ToyService",
                   {"statements": 1, "translated": 1, "holes": [], "style": "structured",
                    "idiomatic": {"promoted_locals": []}}, [dto])  # fmt: skip

    def fake_translate(*a, **kw):
        seen.append(kw)
        return res

    monkeypatch.setattr(P, "translate", fake_translate)
    row = ds.survey_program(corpus / "TOY.cbl", corpus, project, [corpus], tmp_path / "work", None, None,
                            profile={"style": "structured", "idiomatic": True})  # fmt: skip
    assert seen[-1]["style"] == "structured" and seen[-1]["idiomatic"] is True
    assert row["style"] == "structured" and row["companions"] == ["ToyServiceRecords"]
    assert (tmp_path / "work" / "ports" / "TOY.cbl" / "service" / "ToyServiceRecords.java").is_file()
    # without a profile the row is what every survey before it wrote
    plain = ds.survey_program(corpus / "TOY.cbl", corpus, project, [corpus], tmp_path / "work2", None, None)
    assert "style" not in plain and "companions" not in plain


# #10822: every caller of det.program.translate says whether its port is typed. The API's defaults are byte storage
# (unit tests rely on them), the product's are typed groups: a caller that leaves them out silently proves or measures
# a port nobody ships. An exempt call (file, function) states why.
_REPO = Path(__file__).resolve().parents[2]
_EXEMPT = {
    ("gitgalaxy/tools/cobol_to_java/cobol_to_java_batch_forge.py", "_port_sort"): "a synthetic lowered SORT program",
}


def _translate_calls(tree: ast.Module) -> list[tuple[str, ast.Call]]:
    """(enclosing function, call) of every `<det.program alias>.translate(...)`."""
    aliases = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").endswith("cobol_to_java.det"):
            aliases |= {a.asname or a.name for a in node.names if a.name == "program"}
    found: dict[ast.Call, str] = {}
    for fn in ast.walk(tree):  # breadth first: the innermost function is written last
        if not isinstance(fn, ast.FunctionDef):
            continue
        for node in ast.walk(fn):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "translate"
                    and isinstance(node.func.value, ast.Name) and node.func.value.id in aliases):  # fmt: skip
                found[node] = fn.name
    return [(name, call) for call, name in found.items()]


def test_every_translator_caller_states_the_typing() -> None:
    seen, missing = set(), []
    for root in ("gitgalaxy", "tests/tools"):
        for path in sorted((_REPO / root).rglob("*.py")):
            if path.name.startswith("test_"):
                continue
            text = path.read_text(encoding="utf-8")
            if "translate(" not in text:
                continue
            for fn, call in _translate_calls(ast.parse(text)):
                site = (path.relative_to(_REPO).as_posix(), fn)
                seen.add(site)
                keywords = [k.value for k in call.keywords if k.arg is None]
                by_options = any(
                    isinstance(v, ast.Call) and getattr(v.func, "id", "") == "translate_options" for v in keywords
                )
                names = {k.arg for k in call.keywords}
                # typed and groups are the 8th and 9th parameters
                stated = len(call.args) >= 9 or {"typed", "groups"} <= names or by_options
                if not stated and site not in _EXEMPT:
                    missing.append(site)
    assert not missing, f"translate() without typed / groups (the product default is True, True): {missing}"
    assert set(_EXEMPT) <= seen
    assert ("tests/tools/det_port.py", "_port_case") in seen and len(seen) >= 7
