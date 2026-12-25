"""#4510: the MVS 3.8J snippet runner, without a box: the decks it builds and how it reads a printer file."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "tools" / "box" / "mvs38j"))

import snippets  # noqa: E402


def test_every_snippet_becomes_a_deck_or_is_skipped_by_name(tmp_path: Path):
    meta = snippets.decks(tmp_path)
    assert len(meta["run"]) + len(meta["skipped"]) == len(snippets.all_cases())
    assert set(meta["skipped"].values()) <= {
        f"opcode {op} is post-S/370 (not in MVS 3.8J IFOX00; requires #4050)" for op in ("BAS", "BASR")
    }
    for deck in (tmp_path / "decks").glob("*.jcl"):
        cards = deck.read_text(encoding="ascii").splitlines()
        assert max(map(len, cards)) <= 80, deck.name
        assert not any("W_" in c for c in cards), f"{deck.name}: IFOX00 takes no underscore in a symbol"
        assert any(c.startswith("//SYSGO ") for c in cards)


def test_compare_reads_the_registers_a_job_printed(tmp_path: Path):
    meta = snippets.decks(tmp_path)
    num = next(n for n, name in meta["run"] if name == "la-1")
    registers = b"".join(v.to_bytes(4, "big") for v in (1, 2, 4096, 0, 0, 0)).ljust(32, b"\0")
    log = "".join(f"GGSNIP {num:04d} {registers[i : i + 16].hex().upper()}\n" for i in (0, 16))
    res = snippets.compare(tmp_path, log)
    assert res["agree"] == ["la-1"] and not res["differ"]
    wrong = snippets.compare(tmp_path, log.replace("00000002", "00000003"))
    assert wrong["differ"]["la-1"] == {"R3": {"interpreter": 2, "box": 3}}
