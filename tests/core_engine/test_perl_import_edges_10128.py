"""#10128: a perl `use` loads a `.pm` by its path below an include root, and a heredoc body is text wherever it opens."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _timing import assert_scales_linearly  # type: ignore

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.galaxyscope import extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANG = LANGUAGE_DEFINITIONS["perl"]
_REGEX = _LANG["rules"]["_dependency_capture"]


def _resolve(token: str, files: list[str], here: str = "t/basic.t") -> str | None:
    sensor = NetworkRiskSensor()
    sensor._by_norm_path = {path: path for path in [here, *files]}
    resolution_map: dict[str, list[str]] = {}
    for path in [here, *files]:
        name = path.rsplit("/", 1)[-1]
        for key in {name, name.rsplit(".", 1)[0]}:
            resolution_map.setdefault(key, []).append(path)
    return sensor._resolve_target(token, resolution_map, here, src_lang="perl")


@pytest.mark.parametrize("root", ["lib", "perl5"])
def test_the_file_at_exactly_the_module_path_wins(root):
    files = [f"{root}/HTTP/Server/PSGI.pm", f"{root}/Plack/Handler/HTTP/Server/PSGI.pm"]
    assert _resolve("HTTP::Server::PSGI", files) == files[0]


def test_a_bare_name_does_not_take_a_module_nested_below_a_root():
    assert _resolve("CGI", ["lib/Plack/Handler/CGI.pm"]) is None


def test_a_bare_name_takes_the_module_at_the_root():
    assert _resolve("CGI", ["lib/CGI.pm", "lib/Plack/Handler/CGI.pm"]) == "lib/CGI.pm"


def test_a_layout_with_no_include_root_is_unchanged():
    assert _resolve("Helper", ["tools/support/Helper.pm"]) == "tools/support/Helper.pm"


@pytest.mark.parametrize("sibling", ["t/response.t", "bin/response.pl"])
def test_a_bareword_never_loads_a_script(sibling):
    assert _resolve("response", [sibling]) is None


@pytest.mark.parametrize(
    "opener",
    [
        '    <<"END";',
        "my %h = (k => <<'END');",
        "sub text { <<END }",
        "setup(); <<~END;",
        "my $t = $x ? <<END : '';",
        "my $t = $x || <<END;",
        "my $t = $x && <<END;",
        "my $t = [<<END];",
        "die <<END;",
        "warn <<'END';",
        "print $fh <<END;",
        "print {$fh} <<END;",
        "print STDERR <<END;",
        "printf OUT <<END;",
    ],
)
def test_use_inside_a_heredoc_is_no_import_wherever_it_opens(opener):
    src = f"use Real::Before;\n{opener}\nuse Doc::Only;\nEND\nuse Real::After;\n"
    assert extract_raw_imports(_REGEX, src, _LANG) == {"Real::Before", "Real::After"}


@pytest.mark.parametrize("line", ["my $n = $x << WIDTH;", "my $n = 1<<WIDTH;", "<<NEVER_CLOSED;"])
def test_a_shift_or_an_unterminated_opener_blanks_nothing(line):
    src = f"{line}\nuse Real::Next;\nWIDTH\n"
    assert extract_raw_imports(_REGEX, src, _LANG) == {"Real::Next"}


@pytest.mark.parametrize("unit", ["print ", "{<<A", "<<A\n", "print {$", "; "])
def test_the_opener_stays_linear(unit):
    assert_scales_linearly(lambda n: extract_raw_imports(_REGEX, unit * n, _LANG), 5_000, 20_000)
