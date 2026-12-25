"""
Receiver types (Python): the local evidence the call resolver's `typed` step reads.

`calls_out_receiver_types` maps a receiver the function calls methods on to the class
this same function shows it to be -- `app = FastAPI()`, `def f(ch: Channel)`,
`with Session() as s`, `self.parser = mod.Parser()`. A receiver with conflicting
evidence, also assigned from a non-call, or bound by a `for` loop is left out rather
than guessed. Driven through `StructuralExtractor.splice()`, the path a scan takes.

`@from:<receiver>` keeps the head of the constructor chain, and `core/python_outside_receivers`
(tested below, #10711 / #10712) says which receivers belong to a module outside the repository.
"""

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.python_outside_receivers import (
    chain_targets,
    class_bodies,
    class_body_facts,
    class_self_origins,
    drop_rebound_origins,
    inherit_self_facts,
    is_constructor_chain,
    is_outside_receiver,
    multi_target_names,
    outside_names,
    repo_module_names,
    tuple_bindings,
)
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _types(code: str, lang: str = "python") -> dict[str, dict[str, str]]:
    functions = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {f["name"]: f.get("calls_out_receiver_types", {}) for f in functions}


def test_constructor_assignment_annotation_and_with():
    code = (
        "def run(ch: Channel, n):\n"
        "    app = FastAPI()\n"
        "    self.parser = mod.Parser(n)\n"
        "    with Session(cfg) as s:\n"
        "        s.commit()\n"
        "    app.post('/')\n"
        "    ch.getHost()\n"
        "    self.parser.feed(n)\n"
    )
    assert _types(code)["run"] == {
        "app": "FastAPI",
        "ch": "Channel",
        "self.parser": "Parser",
        "s": "Session",
        # an annotation (`ch`) names no constructor
        "@from:app": "FastAPI",
        "@from:self.parser": "mod",
        "@from:s": "Session",
    }


def test_only_receivers_the_function_calls_methods_on():
    code = "def run():\n    app = FastAPI()\n    other = Thing()\n    app.get('/')\n"
    assert _types(code)["run"] == {"app": "FastAPI", "@from:app": "FastAPI"}


def test_conflicting_or_non_call_evidence_is_blanked():
    code = (
        "def run(flag):\n"
        "    a = Foo()\n    a = Bar()\n"
        "    b = Foo()\n    b = other\n"
        "    for c in items:\n        c.go()\n"
        "    c = Foo()\n"
        "    a.m()\n    b.m()\n    c.m()\n"
    )
    # "" = bound here with no single known class: no type, and it hides a module-level one
    assert _types(code)["run"] == {"a": "", "b": "", "c": ""}


def test_annotated_assignment_uses_the_annotation():
    code = "def run():\n    x: Store = make_store()\n    x.save()\n"
    assert _types(code)["run"] == {"x": "Store"}


def test_comparison_and_augmented_assignment_are_not_evidence():
    code = "def run(x: Store):\n    if x == Other():\n        pass\n    x += 1\n    x.save()\n"
    assert _types(code)["run"] == {"x": "Store"}


def test_languages_without_the_flag_record_nothing():
    code = "sub run {\n  my $app = App->new();\n  $app->start();\n}\n"
    assert _types(code, "perl")["run"] == {}
    # #8161 (X3): JavaScript now types `new T()` locals (core/receiver_types.py)
    code = "function run() {\n  const app = new App();\n  app.start();\n}\n"
    assert _types(code, "javascript")["run"] == {"app": "App"}
    assert LANGUAGE_DEFINITIONS["python"].get("calls_out_receiver_types") is True
    assert "calls_out_receiver_types" not in LANGUAGE_DEFINITIONS["python"]["rules"]


_FILE = {
    "raw_imports": ["sys, logging", "util", ".sibling", ("pathlib", "Path")],
    "namespace_imports": {"np": "numpy", "Jar": "util.Jar", "from PIL": "Image"},
}


def test_only_modules_the_scan_does_not_hold_are_outside():
    repo = repo_module_names(["app.py", "util.py", "pkg/logging.py"])
    assert outside_names(_FILE, repo) == {"sys", "pathlib", "np"}


def test_a_dotted_import_ending_in_a_repo_file_is_not_outside():
    """`import lib.logging as log`: the repo's `logging.py`, installed under `lib/` on the device."""
    repo = repo_module_names(["app.py", "logging.py"])
    file = {"raw_imports": ["lib.logging"], "namespace_imports": {"log": "lib.logging"}}
    assert outside_names(file, repo) == frozenset()


def test_a_package_scan_root_trusts_only_the_standard_library():
    """`src/requests/` scanned on its own: `import requests` names a directory no path shows."""
    repo = repo_module_names(["__init__.py", "api.py"])
    assert outside_names({"raw_imports": ["requests", "sys"]}, repo) == {"sys"}


def test_constructor_chains():
    assert is_constructor_chain("threading.Event")
    assert is_constructor_chain("logging.getLogger")
    assert not is_constructor_chain("copy.copy")


def test_the_unit_binding_beats_the_module_binding():
    outside = frozenset({"logging"})
    held = {"log": "getLogger", "@from:log": "logging"}
    assert is_outside_receiver("log", {}, held, frozenset(), outside)
    # the unit binds `log` itself, or takes it as a parameter: the module's logger is not it
    assert not is_outside_receiver("log", {"log": "Jar"}, held, frozenset(), outside)
    assert not is_outside_receiver("log", {}, held, frozenset({"log"}), outside)


def test_a_name_the_module_rebinds_is_judged_by_what_binds_it():
    outside = frozenset({"sys"})
    assert is_outside_receiver("sys", {}, {}, frozenset(), outside)
    assert not is_outside_receiver("sys", {}, {"sys": "make_sys"}, frozenset(), outside)


def test_a_none_placeholder_does_not_hide_where_a_receiver_comes_from():
    start = _types("def start(self):\n    self.done = None\n    self.done = threading.Event()\n    self.done.set()\n")
    assert start["start"]["@from:self.done"] == "threading"
    stop = _types("def stop(self):\n    self.done = None\n    log()\n")
    assert stop["stop"]["@none:self.done"] == "1"


def test_lower_case_library_factories():
    for chain in ("collections.defaultdict", "deque", "Path.cwd", "datetime.datetime.now", "dt.date.today"):
        assert is_constructor_chain(chain), chain
    for chain in ("now", "self.now", "typing.cast", "functools.reduce"):
        assert not is_constructor_chain(chain), chain


def test_a_class_attribute_is_a_librarys_only_if_every_binding_is():
    key, outside = ("python", "Job"), frozenset({"threading"})
    event = {"self.done": "Event", "@from:self.done": "threading"}
    none = {"self.done": "", "@none:self.done": "1"}
    assert class_self_origins([(key, none, outside), (key, event, outside)])[key] == {"@from:self.done": "@outside"}
    assert class_self_origins([(key, event, outside), (key, {"self.done": "Jar"}, outside)])[key] == {}
    # the file that binds it judges the import: `threading` is a repo module there
    assert class_self_origins([(key, event, frozenset())])[key] == {}


def test_a_rebinding_replaces_an_inherited_origin():
    held = {}
    inherit_self_facts(held, {"self.done": "Event", "@from:self.done": "@outside"})
    drop_rebound_origins(held, {"self.done": "", "@none:self.done": "1"})
    assert held["@from:self.done"] == "@outside"
    drop_rebound_origins(held, {"self.done": "Jar"})
    assert "@from:self.done" not in held
    inherit_self_facts(held, {"self.done": "Event", "@from:self.done": "@outside"})
    inherit_self_facts(held, {"self.done": "Jar"})
    assert "@from:self.done" not in held


def _module_facts(code: str) -> dict[str, str]:
    return next(v for k, v in _types(code).items() if k == "__global_context__")


def test_an_annotated_none_placeholder_names_a_type_and_no_origin():
    code = "class Job:\n    def stop(self):\n        self.done: Event = None\n        self.done.set()\n"
    facts = _types(code)["stop"]
    assert facts["self.done"] == "Event"
    assert facts["@none:self.done"] == "1"
    assert "@from:self.done" not in facts


def test_tuple_and_chained_assignments_pair_each_target_with_its_value():
    assert list(tuple_bindings("a, self.b = f(1, 2), g()  # c, d\n")) == [("a", "f(1, 2)"), ("self.b", "g()")]
    assert list(tuple_bindings("(a, b) = (X(), None)\n")) == [("a", "X()"), ("b", "None")]
    # an unpacked call, or a value that does not end on the line, pairs nothing
    assert list(tuple_bindings("a, b = pair()\n")) == [("a", ""), ("b", "")]
    assert list(tuple_bindings("a, b = X(\n")) == [("a", ""), ("b", "")]
    assert chain_targets(" self.b = c = Lock()") == (["self.b", "c"], "Lock()")
    assert multi_target_names("x = y = f()\nself.a, self.b = 1, 2\nz == 3\n") == {"x", "y", "self.a", "self.b"}


def test_tuple_assigned_attributes_keep_their_origins():
    code = (
        "class Job:\n"
        "    def __init__(self):\n"
        "        self.lock, self.jobs = threading.Lock(), Jar()\n"
        "        self.a = self.b = threading.Event()\n"
        "        self.lock.acquire()\n"
        "        self.jobs.add()\n"
        "        self.a.set()\n"
        "        self.b.set()\n"
    )
    facts = _types(code)["__init__"]
    assert facts["@from:self.lock"] == "threading"
    assert facts["self.jobs"] == "Jar"
    assert facts["@from:self.a"] == facts["@from:self.b"] == "threading"


def test_class_body_attributes_are_recorded_by_class():
    code = (
        "class Job(Base,\n"
        "          metaclass=Meta):\n"
        "    lock = threading.Lock()\n"
        "    owner = models.ForeignKey(User)\n"
        "    done: Event = None\n"
        "    options = dict(\n"
        "        timer=threading.Timer(1),\n"
        "    )\n"
        "\n"
        "    class Inner:\n"
        "        event = threading.Event()\n"
        "\n"
        "    def run(self):\n"
        "        self.lock.acquire()\n"
        "\n"
        "    jobs = queue.Queue()\n"
        "\n"
        "other = threading.Lock()\n"
    )
    found = class_body_facts(_module_facts(code))
    assert found["Job"]["@from:self.lock"] == "threading"
    assert found["Job"]["@from:self.jobs"] == "queue"
    assert found["Job"]["@none:self.done"] == "1"
    assert found["Inner"]["@from:self.event"] == "threading"
    # a relation field's instance attribute is the related object; a call's keyword is no attribute
    for absent in ("self.owner", "self.timer", "self.event", "self.other"):
        assert absent not in found["Job"]


def test_class_bodies_skips_a_header_word_inside_a_literal():
    code = 'x = """\nclass Not:\n    y = 1\n"""\n'
    assert list(class_bodies(code, "x = \n\n\n\n")) == []


def test_a_rebinding_replaces_the_cls_alias_too():
    held = {"@from:cls.lock": "@outside", "@from:self.lock": "@outside"}
    inherit_self_facts(held, {"self.lock": "Jar"})
    assert held == {"self.lock": "Jar"}


def test_a_call_argument_line_is_not_a_tuple_assignment():
    """#11127: `router, prefix="/b"` continuing a call binds nothing, so it must not hide `router`'s type."""
    text = 'router = APIRouter()\nother.include_router(\n    router, prefix="", default=Plain\n)\nlock, n = f(), 1\n'
    assert dict(tuple_bindings(text)) == {"lock": "f()", "n": "1"}
    assert multi_target_names(text) == {"lock", "n"}
