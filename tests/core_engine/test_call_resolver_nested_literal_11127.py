"""#11127: calls through a literal held under a key of another object, and through a field of a typed receiver."""

from __future__ import annotations

import pytest

from gitgalaxy.core.call_resolver import _ts_class_fields
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _shapes(code: str) -> list[str | None]:
    detector = StructuralExtractor("typescript", LANGUAGE_DEFINITIONS)
    rules = LANGUAGE_DEFINITIONS["typescript"]["rules"]
    satellites, _ = detector._slice_by_braces(code, "typescript", rules, 0, {})
    return [s.get("def_shape") for s in satellites if s["name"] == "run"]


@pytest.mark.parametrize(
    "code, expected",
    [
        ("const api = { jobs: { run() {} } };\n", "member:.api.jobs"),
        ("const api = {};\napi.jobs = { run() {} };\n", "member:.api.jobs"),
        ("module.exports = { jobs: { run() {} } };\n", "member:.=.jobs"),
        # the path is unknown once something may replace the member
        ("const api = { jobs: { run() {} } };\napi.jobs = make();\n", "member:.jobs"),
        ("const api = { ...base, jobs: { run() {} } };\n", "member:.jobs"),
        ("const api = { jobs: { ...base, run() {} } };\n", "member:.jobs"),
    ],
)
def test_a_held_literal_records_its_path_only_when_known(code: str, expected: str) -> None:
    assert _shapes(code) == [expected]


def test_typescript_field_types_need_one_declaring_file() -> None:
    def parsed(path: str, name: str) -> dict:
        return {"path": path, "lang_id": "typescript", "classes": [{"name": name, "field_types": {"users": "Repo"}}]}

    assert _ts_class_fields([parsed("db.ts", "Db")]) == {"Db": ("db.ts", {"users": "Repo"})}
    assert _ts_class_fields([parsed("db.ts", "Db"), parsed("other.ts", "Db")]) == {}
