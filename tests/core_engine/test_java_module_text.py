"""#10708: the text a Java / Apex class runs outside every method keeps its calls and drops declarations."""

from gitgalaxy.core.java_module_text import module_text


def _blanked(text: str) -> str:
    return module_text(text, text)


def test_a_field_initialiser_call_survives():
    assert "helper()" in _blanked("class A {\n  int v = helper();\n}\n")


def test_a_static_initialiser_call_survives():
    assert "helper()" in _blanked("class A {\n  static { helper(); new Thing(); }\n}\n")


def test_an_accessor_return_call_survives():
    assert "load()" in _blanked("class A {\n  String x { get { return load(); } }\n}\n")


def test_a_bodiless_method_is_blanked():
    out = _blanked("interface A {\n  int size() throws IOException;\n  void run(int x);\n}\n")
    assert "size" not in out and "run" not in out


def test_an_annotation_and_its_arguments_are_blanked():
    out = _blanked("@Table(name = lookup())\nclass A {\n  @Override\n  int v = go();\n}\n")
    assert "lookup" not in out and "go()" in out


def test_a_record_header_is_blanked_and_lines_are_kept():
    text = "record P(int x, int y) {\n  static int z = f();\n}\n"
    out = _blanked(text)
    assert "P(" not in out and "f()" in out
    assert out.count("\n") == text.count("\n") and len(out) == len(text)


def test_a_groovy_script_body_call_survives_and_an_interface_method_is_blanked():
    out = _blanked("interface S {\n  int area()\n}\ndef helper(x) { x }\nhelper(1)\n")
    assert "area" not in out and "helper(1)" in out
