from gitgalaxy.core.php_module_text import module_text


def test_a_file_level_statement_is_kept_and_the_tag_is_not():
    out = module_text("<?php\nhelper();\n")
    assert "helper();" in out and "<?php" not in out


def test_a_call_with_arguments_on_later_lines_is_kept_whole():
    out = module_text("<?php\nhelper(\n    1\n);\n")
    assert "helper(\n    1\n);" in out


def test_inline_html_outside_the_tags_is_blanked_and_lines_are_kept():
    src = "<?php\na();\n?>\n<p>helper()</p>\n<?php b(); ?>\n"
    out = module_text(src)
    assert "helper" not in out and "a();" in out and "b();" in out
    assert out.count("\n") == src.count("\n")


def test_use_namespace_and_bodiless_function_heads_are_blanked():
    out = module_text(
        "<?php\nnamespace App;\nuse Util\\Helper;\ninterface S {\n    public function size(): int;\n}\n#[Route('/a')]\n"
    )
    assert "Helper" not in out and "size" not in out and "Route" not in out


def test_a_function_call_that_ends_in_a_semicolon_is_not_a_head():
    assert "size(1);" in module_text("<?php\n$x = size(1);\n")
