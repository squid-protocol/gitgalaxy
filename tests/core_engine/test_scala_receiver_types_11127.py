"""#11127: Scala receiver types. The catalog (CALL-SCA-018+) covers the edges; this pins the scope rules and cost."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _timing import assert_scales_linearly

from gitgalaxy.core.receiver_types import index_scala_file, scala_class_field_types, scala_receiver_types

_FILE = """class Db(users: Repo)
object Db {
  val max: Int = 1
}
class S[A](repo: Repo, db: Db) {
  val own = new Repo()
  val made = Repo("x")
  def go(): Unit = BODY
}
"""


def _types(body: str, receiver: str) -> dict[str, str]:
    text = _FILE.replace("BODY", body)
    return scala_receiver_types(
        text[text.index("  def go") :], {receiver}, index_scala_file(text), text.index("  def go")
    )


@pytest.mark.parametrize(
    "body, receiver, expected",
    [
        ("repo.save()", "repo", {"repo": "Repo"}),
        ("this.own.save()", "this.own", {"this.own": "Repo"}),
        # a name the unit binds with no readable type is not the member of the same name
        ("xs.foreach(repo => repo.save())", "repo", {"repo": ""}),
        ("for { repo <- load() } repo.save()", "repo", {"repo": ""}),
        ("x match { case (repo, _) => repo.save() }", "repo", {"repo": ""}),
        ("x match { case repo: Other => repo.save() }", "repo", {"repo": "Other"}),
        ("{ val repo = load(); repo.save() }", "repo", {"repo": ""}),
        # a companion `apply` is not proven to build its class
        ("made.save()", "made", {"made": ""}),
        ("{ val a: A = null.asInstanceOf[A]; a.save() }", "a", {"a": ""}),
    ],
)
def test_the_unit_wins_over_the_class(body, receiver, expected):
    assert _types(body, receiver) == expected


def test_companion_object_does_not_hide_the_class_fields():
    assert scala_class_field_types(index_scala_file(_FILE))["Db"] == {"users": "Repo"}


@pytest.mark.parametrize(
    "unit",
    [
        "class A(private val a: B, c: D) {\n  val e: F = null\n}\n",
        "  x match { case a if b => c }\n",
    ],
)
def test_indexing_scales_linearly(unit):
    def run(copies):
        text = unit * copies
        scala_receiver_types(text[:2000], {"a"}, index_scala_file(text), 0)

    assert_scales_linearly(run, 3000, 12000)
