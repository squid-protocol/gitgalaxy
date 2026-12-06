"""Reader for tests/crucible_pins.toml, the one manifest of crucible pins (stdlib only).

TOML, because it is commented, diffable and a one-line `ref = "..."` edit. Read with tomllib (the Python
floor is 3.11, #3322). Used by the three tests/_*crucible_pin.py wrappers and
tests/tools/crucible_pins.py.
"""

import tomllib
from pathlib import Path

MANIFEST = Path(__file__).resolve().parent / "crucible_pins.toml"
NAMES = ("language", "estate", "cics")


def load(path=MANIFEST):
    text = Path(path).read_text(encoding="utf-8")
    return tomllib.loads(text)


def entry(name, path=MANIFEST):
    pins = load(path)
    if name not in pins:
        raise KeyError(f"no crucible named {name!r} in {path} (have: {', '.join(pins)})")
    return pins[name]
