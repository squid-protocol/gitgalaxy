"""The SOP-003 R1 draw is seeded, uniform, and uses only function identities (#8863)."""

from __future__ import annotations

import sop003_draw_sample as d


def _tree(tmp_path):
    (tmp_path / "a.py").write_text(
        "def f():\n    pass\n\nclass C:\n    def g(self):\n        return 1\n", encoding="utf-8"
    )
    (tmp_path / "b.py").write_text("async def h():\n    return 2\n", encoding="utf-8")
    (tmp_path / "bad.py").write_text("def (:\n", encoding="utf-8")  # does not parse: no independent boundary
    return tmp_path


def test_enumerates_every_function_and_method_and_skips_unparseable_files(tmp_path):
    funcs, frame = d.enumerate_functions(_tree(tmp_path), (".py",))
    assert [(f["file"], f["name"]) for f in funcs] == [("a.py", "f"), ("a.py", "g"), ("b.py", "h")]
    assert funcs[1]["start"] == 5 and funcs[1]["end"] == 6
    assert frame["files"] == 3 and frame["unparseable_list"] == [
        "bad.py"
    ]  # skipped files are reported, not dropped silently


def test_the_frame_is_the_whole_data_tree_not_one_subdirectory_and_records_the_decorator_line(tmp_path):
    (tmp_path / "python").mkdir()
    (tmp_path / "embedded_python").mkdir()
    (tmp_path / "python" / "a.py").write_text("@dec\n@other\ndef f():\n    pass\n", encoding="utf-8")
    (tmp_path / "embedded_python" / "b.pyi").write_text("def g(): ...\n", encoding="utf-8")
    (tmp_path / "python" / "notes.txt").write_text("def nope(): pass\n", encoding="utf-8")
    funcs, _ = d.enumerate_functions(tmp_path, (".py", ".pyi", ".pyw"))
    assert {(f["file"], f["name"]) for f in funcs} == {("python/a.py", "f"), ("embedded_python/b.pyi", "g")}
    f = next(f for f in funcs if f["name"] == "f")
    assert f["start"] == 3 and f["alias_start"] == 1  # the oracle reaches it by either line


def test_draw_is_seeded_and_never_exceeds_the_population(tmp_path):
    funcs = [{"file": f"f{i}.py", "start": 1, "end": 2, "name": "x"} for i in range(50)]
    assert d.draw(funcs, 10, 1) == d.draw(funcs, 10, 1)
    assert d.draw(funcs, 10, 1) != d.draw(funcs, 10, 2)
    assert len({(f["file"], f["start"]) for f in d.draw(funcs, 10, 1)}) == 10
    assert d.draw(funcs, 100, 1) == funcs  # a census
