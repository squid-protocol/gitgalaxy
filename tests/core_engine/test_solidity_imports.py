"""#10718: the remappings a Solidity project declares, and which one places a specifier."""

from pathlib import Path

from gitgalaxy.core.solidity_imports import ancestors, declared_remappings, remapped_path


def test_both_manifests_are_read_and_comments_and_junk_are_not(tmp_path: Path) -> None:
    (tmp_path / "foundry.toml").write_text(
        '[profile.default]\nremappings = ["a/=lib/a/", 1]\n[profile.ci]\nremappings = ["b/=lib/b/"]\n',
        encoding="utf-8",
    )
    (tmp_path / "remappings.txt").write_text(
        "# c/=lib/c/\r\n\r\nsrc:d/=lib/d/\r\nnot a remapping\r\n", encoding="utf-8"
    )
    assert declared_remappings(str(tmp_path), "") == [("", "a/", "lib/a/"), ("src", "d/", "lib/d/")]


def test_no_manifest_and_a_broken_one_declare_nothing(tmp_path: Path) -> None:
    assert declared_remappings(str(tmp_path), "") == []
    (tmp_path / "foundry.toml").write_text("[profile.default\n", encoding="utf-8")
    assert declared_remappings(str(tmp_path), "") == []


def test_the_longest_context_then_the_longest_prefix_places_the_specifier() -> None:
    remappings = [("", "a/", "one/"), ("", "a/b/", "two/"), ("test", "a/", "three/")]
    assert remapped_path(remappings, "a/b/C.sol", "src/M.sol") == "two/C.sol"
    assert remapped_path(remappings, "a/b/C.sol", "test/M.sol") == "three/b/C.sol"
    assert remapped_path(remappings, "z/C.sol", "src/M.sol") is None


def test_ancestors_run_from_the_importer_to_the_root() -> None:
    assert ancestors("a/b/M.sol") == ["a/b", "a", ""]
    assert ancestors("M.sol") == [""]
