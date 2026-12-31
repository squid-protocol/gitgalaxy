"""What a golden check saw move, as a file another job can read (#9119).

A PR labelled `golden:owed` commits no snapshots: its golden checks stay red and leave one of these files per snapshot.
`tests/tools/golden_group.py` compares the sum of them with what the group's one bless moved. Paths only, no values: two PRs
that both move a total each see a different number for it.
"""

import json
import os
import re
from collections.abc import Iterable
from pathlib import Path

DIR_ENV = "GOLDEN_MOVEMENT_DIR"


def golden_key(line: object) -> str:
    """The snapshot path of one golden_diff.DiffLine (its segments, without the values)."""
    return "/".join(str(s) for s in getattr(line, "segments", ()) or ()) or str(line)


def doom_key(line: str) -> str:
    """The field or file of one doom_rosetta_check.diff_golden line, without its values."""
    if m := re.match(r"(file|exclusion) (?:added|removed): (.*)$", line):
        return f"{m[1]} {m[2]}"
    return line.split(": ", 1)[0]


def write(name: str, moved: Iterable[str]) -> Path | None:
    """Record the movement of one snapshot; nothing when no job asked for it."""
    folder = os.environ.get(DIR_ENV)
    if not folder:
        return None
    path = Path(folder) / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"name": name, "moved": sorted(set(moved))}), encoding="utf-8")
    return path


def read(folder: Path) -> dict[str, set[str]]:
    """{snapshot: moved paths} of every record under a folder. A file that is not a record is an error, not a skip."""
    out: dict[str, set[str]] = {}
    for path in sorted(folder.rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        name, moved = data["name"], data["moved"]
        if not isinstance(name, str) or not all(isinstance(x, str) for x in moved):
            raise ValueError(f"{path.name} is not a movement record")
        out.setdefault(name, set()).update(moved)
    return out
