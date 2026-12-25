"""#10708: a Perl file's code outside every sub keeps its calls and drops the data section."""

from gitgalaxy.core.perl_module_text import module_text


def test_file_level_calls_survive():
    text = "use strict;\nhelper(1);\nHelper->help;\n"
    assert module_text(text) == text


def test_the_data_section_is_blanked_and_lines_are_kept():
    text = "helper();\n__END__\nother();\n"
    out = module_text(text)
    assert "helper()" in out and "other" not in out
    assert out.count("\n") == text.count("\n") and len(out) == len(text)


def test_a_data_marker_inside_a_line_is_not_a_section():
    text = "my $x = '__END__' . helper();\n"
    assert module_text(text) == text
