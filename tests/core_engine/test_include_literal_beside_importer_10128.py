"""#10128: an extensionless include names a file of exactly that name, also in the importer's own directory."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor  # noqa: E402

_HERE = "include/fmt/chrono.h"


def _resolve(token: str, files: list[str], lang: str) -> str | None:
    sensor = NetworkRiskSensor()
    sensor._by_norm_path = {path: path for path in files}
    resolution_map: dict[str, list[str]] = {}
    for path in files:
        name = path.rsplit("/", 1)[-1]
        for key in {name, name.rsplit(".", 1)[0]}:
            resolution_map.setdefault(key, []).append(path)
    return sensor._resolve_target(token, resolution_map, _HERE, src_lang=lang)


@pytest.mark.parametrize("lang", ["c", "cpp"])
@pytest.mark.parametrize("token", ["ostream", "locale", "memory", "string"])
def test_a_system_header_name_never_takes_the_header_beside_it(lang: str, token: str) -> None:
    assert _resolve(token, [_HERE, f"include/fmt/{token}.h"], lang) is None


@pytest.mark.parametrize("lang", ["c", "cpp"])
def test_the_exact_file_and_the_spelled_header_still_resolve(lang: str) -> None:
    files = [_HERE, "include/fmt/ostream", "include/fmt/format.h"]
    assert _resolve("ostream", files, lang) == "include/fmt/ostream"
    assert _resolve("format.h", files, lang) == "include/fmt/format.h"
