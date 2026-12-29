"""#11127: Dart receiver types. The catalog (CALL-DART-039+) covers the edges; this pins the scope rules and cost."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _timing import assert_scales_linearly

from gitgalaxy.core.receiver_types import dart_class_field_types, dart_receiver_types, index_dart_file

_FILE = """typedef Alias = Repo;
class S<Item> extends State<W> implements Comparable<S> {
  final Repo repo;
  late final Repo? _spare;
  final made = Repo.named();
  var own = Repo();
  Db get db => _db;
  List<Repo> all = [];
  S(this.repo);
  void go() {
    BODY
  }
}
extension X on List<int> {
  void save() {}
}
"""


def _types(body: str, receiver: str) -> dict[str, str]:
    text = _FILE.replace("BODY", body)
    start = text.index("  void go")
    return dart_receiver_types(text[start : text.index("extension X")], {receiver}, index_dart_file(text), start)


@pytest.mark.parametrize(
    "body, receiver, expected",
    [
        ("repo.save();", "repo", {"repo": "Repo"}),
        ("this._spare.save();", "this._spare", {"this._spare": "Repo"}),
        ("own.save();", "own", {"own": "Repo"}),
        ("db.save();", "db", {"db": "Db"}),
        ("all.clear();", "all", {"all": "List"}),
        # a factory or static call is not proven to build its class
        ("made.save();", "made", {"made": ""}),
        # the unit's own binding wins over the field of the same name
        ("Other repo = f(); repo.save();", "repo", {"repo": "Other"}),
        ("var repo = load(); repo.save();", "repo", {"repo": ""}),
        ("final repo = Repo().child; repo.save();", "repo", {"repo": ""}),
        ("xs.forEach((repo) => repo.save());", "repo", {"repo": ""}),
        ("for (final repo in xs) { repo.save(); }", "repo", {"repo": ""}),
        ("try {} catch (repo) { repo.save(); }", "repo", {"repo": ""}),
        # a condition is no closure parameter list
        ("if (repo) { repo.save(); }", "repo", {"repo": "Repo"}),
        # a type the walk cannot use
        ("Item a = f(); a.save();", "a", {"a": ""}),
        ("Alias a = f(); a.save();", "a", {"a": ""}),
        ("ui.Image a = f(); a.save();", "a", {"a": ""}),
        ("dynamic a = f(); a.save();", "a", {}),
        ("int a = 0; a.save();", "a", {"a": "int"}),
        ("return a.save();", "a", {}),
    ],
)
def test_the_unit_wins_over_the_class(body, receiver, expected):
    assert _types(body, receiver) == expected


def test_class_fields_and_extensions():
    index = index_dart_file(_FILE)
    assert dart_class_field_types(index)["S"]["_spare"] == "Repo"
    assert len(index.extensions) == 1


@pytest.mark.parametrize(
    "unit",
    [
        "class A<B> {\n  final C d = E();\n  F g(H i) => j;\n}\n",
        "class A {\n  if (a) { (b, c) => d; }\n",
        "extension type const A(int b) ",
    ],
)
def test_indexing_scales_linearly(unit):
    def run(copies):
        text = unit * copies
        dart_receiver_types(text[:2000], {"a"}, index_dart_file(text), 0)

    assert_scales_linearly(run, 2000, 8000)
