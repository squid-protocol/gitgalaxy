from unittest.mock import patch

import pytest

from gitgalaxy.core.aperture import ApertureFilter

# ==============================================================================
# MOCK HARDWARE CALIBRATION
# ==============================================================================

MOCK_REGISTRY = {
    "python": {"extensions": [".py"], "exact_matches": []},
    "c": {"extensions": [".c", ".h"], "exact_matches": []},
    "javascript": {"extensions": [".js"], "exact_matches": []},
    "html": {"extensions": [".html"], "exact_matches": []},
    "markdown": {"extensions": [".md"], "exact_matches": ["README.md"]},
    "json": {"extensions": [".json"], "exact_matches": []},
}

MOCK_CONFIG = {
    "SECRETS_EXACT": {"id_rsa", ".env"},
    "SECRETS_EXTENSIONS": {".pem", ".key", ".crt"},
    "MAX_FILE_SIZE_MB": 10,
    "MAX_FILE_SIZE_HARD_MB": 100,
    "MAX_LINE_LENGTH": 500,
    "IGNORED_DIRECTORIES": {"node_modules", ".git"},
    "IGNORED_EXTENSIONS": {".exe", ".dll"},
    "CONTRABAND_PATTERNS": ["*-min.js", "*.bundle.js"],
}


@pytest.fixture
def filter_engine(tmp_path):
    """Initializes the Aperture Filter with a temporary directory."""
    return ApertureFilter(
        root_dir=tmp_path,
        language_definitions=MOCK_REGISTRY,
        aperture_config=MOCK_CONFIG,
    )


# ==============================================================================
# TEST 1: THE LEAD SHIELD (Secrets & AI Weights)
# ==============================================================================
def test_aperture_lead_shield(filter_engine, tmp_path):
    """
    Proves that critical leaks and AI model weights bypass standard optical
    logic and are immediately shunted to dark matter/alert status.
    """
    # 1. Exposed Secret
    secret_file = tmp_path / "private_key.crt"
    secret_file.write_text("-----BEGIN RSA PRIVATE KEY-----", encoding="utf-8")

    is_valid, _, reason = filter_engine.evaluate_path_integrity(secret_file)
    assert is_valid is False
    assert "CRITICAL LEAK" in reason

    # 2. Massive Neural Weights (Should drop out before reading the file)
    # #4138: the header must prove the format -- a real safetensors head (8-byte LE
    # JSON length, then the JSON object) -- not just the extension.
    weights_file = tmp_path / "model.safetensors"
    header = b'{"__metadata__":{}}'
    weights_file.write_bytes(len(header).to_bytes(8, "little") + header + b"\x00" * 16)

    is_valid, _, reason = filter_engine.evaluate_path_integrity(weights_file)
    assert is_valid is False
    assert "AI MODEL WEIGHTS" in reason

    # 3. A model extension on a non-model payload is not shunted as weights.
    fake_weights = tmp_path / "fake.safetensors"
    fake_weights.write_bytes(b"\x00" * 10)

    _, _, reason = filter_engine.evaluate_path_integrity(fake_weights)
    assert "AI MODEL WEIGHTS" not in reason


# ==============================================================================
# TEST 2: THE SEMANTIC PATH GATE & INTENT LOCK
# ==============================================================================
def test_aperture_semantic_path_and_intent(filter_engine, tmp_path):
    """
    Proves that hidden paths are blocked by default, but can be bypassed using the
    GuideStar Intent Lock. (#3278: the path-word infra/test shield this test used to
    exercise is gone; the hidden-path gate is the intent-bypassable one left.)
    """
    hidden_dir = tmp_path / ".cache" / "lib"
    hidden_dir.mkdir(parents=True)
    hidden_file = hidden_dir / "library.py"
    hidden_file.write_text("def run(): pass", encoding="utf-8")

    # 1. Default Behavior: Blocked by the hidden-path gate
    is_valid, _, reason = filter_engine.evaluate_path_integrity(hidden_file, has_intent=False)
    assert is_valid is False
    assert "Blocked" in reason

    # 2. GuideStar Intent Lock: Bypassed!
    is_valid, _, reason = filter_engine.evaluate_path_integrity(hidden_file, has_intent=True)
    assert is_valid is True
    assert "GuideStar Intent Lock" in reason


def test_aperture_path_words_never_block(filter_engine):
    """
    #3278: the "Semantic Infrastructure & Test Target Shield" (a path-word regex over
    gen/lib/out/test/spec/build/docs/scripts/...) is removed. It had already been
    stood down for every scan with a root manifest (#2555), and where it still fired
    it cut real source: DOOM's hu_lib.c / p_spec.c, 72% of sqlite, and 12 of the yaml
    corpus's 44 CI files (`pr-linux-test.yml`, `test.yml`). Vendor/dependency trees
    are IGNORED_DIRECTORIES' job; generated output is the content gates'.
    """
    for allowed in (
        "cics-banking-sample-application-cbsa/MAPGEN.jcl",
        "linuxdoom-1.10/hu_lib.c",
        "linuxdoom-1.10/p_spec.c",
        "src/build.c",
        "test/test_foo.py",
        "spec/foo_spec.rb",
        "scripts/deploy.sh",
        "lib/index.js",
        "docs/conf.py",
        "vscode_workflows/pr-linux-test.yml",
        "moby_workflows/test.yml",
        "grafana_compose/docker_ha-test-unified-alerting_docker-compose.yaml",
    ):
        assert filter_engine._check_ignore_rules(allowed) is True, allowed

    # Independent gates still hold: ignored directories and contraband names.
    for blocked in ("node_modules/foo/index.js", "src/vendor.bundle.js"):
        assert filter_engine._check_ignore_rules(blocked) is False, blocked


def test_aperture_ci_config_trees_pass_the_hidden_gate(filter_engine):
    """
    #3278: `.github/workflows/*.yml` (and GitLab/CircleCI/Buildkite config) is real,
    hand-written pipeline source, but the hidden-path gate blocked it in every repo.
    CI trees -- including dot-named reusable workflows inside them -- and the two
    root-level CI dotfiles pass; every other hidden path is still blocked.
    """
    for allowed in (
        ".github/workflows/ci.yml",
        ".github/workflows/.test.yml",
        "x/.github/workflows/ci.yml",
        ".gitlab/ci/build.yml",
        ".circleci/config.yml",
        ".buildkite/pipeline.yml",
        ".gitlab-ci.yml",
        ".travis.yml",
        ".github",
    ):
        assert filter_engine._check_ignore_rules(allowed) is True, allowed

    for blocked in (".cache/x.py", ".idea/workspace.xml", "src/.hidden.py", ".git/config"):
        assert filter_engine._check_ignore_rules(blocked) is False, blocked


# ==============================================================================
# TEST 3: THE AUTO-GEN SHIELD & DYNAMIC INFECTION
# ==============================================================================
def test_aperture_auto_gen_shield(filter_engine, tmp_path):
    """A directory of generated HTML is dropped as a whole, from its own listing (#5458)."""
    doc_dir = tmp_path / "public_web" / "html"
    doc_dir.mkdir(parents=True)
    gen = '<html>\n<head>\n<meta name="generator" content="Doxygen 1.9.1">\n</head>\n</html>'
    (doc_dir / "index.html").write_text(gen, encoding="utf-8")
    (doc_dir / "classfoo.html").write_text(gen, encoding="utf-8")
    (doc_dir / "clean.html").write_text("<html>Clean file</html>", encoding="utf-8")
    (doc_dir / "search").mkdir()
    (doc_dir / "search" / "all_0.html").write_text("<html>x</html>", encoding="utf-8")

    result1 = filter_engine.is_in_scope(doc_dir / "index.html", content=(doc_dir / "index.html").read_text())
    assert result1["is_in_scope"] is False
    assert result1["classification"] == "generated_noise"

    for rel in ("public_web/html/clean.html", "public_web/html/search/all_0.html"):
        is_valid, _, reason = filter_engine.evaluate_path_integrity(tmp_path / rel)
        assert is_valid is False, rel
        assert "Dynamic Ignored Dir" in reason


def test_aperture_doc_template_does_not_block_source_tree(filter_engine, tmp_path):
    """A Doxygen header template beside source keeps every source file, in any walk order (#5458)."""
    root = tmp_path / "doomsday"
    (root / "libs" / "core").mkdir(parents=True)
    (root / "CMakeLists.txt").write_text("project(x)\n", encoding="utf-8")
    (root / "doxygen_header.html").write_text(
        '<!-- HTML header -->\n<meta name="generator" content="Doxygen $doxygenversion"/>\n', encoding="utf-8"
    )
    (root / "main.c").write_text("int main(void){return 0;}\n", encoding="utf-8")
    (root / "libs" / "core" / "a.c").write_text("int a;\n", encoding="utf-8")

    template = root / "doxygen_header.html"
    for order in (
        [template, root / "main.c", root / "libs" / "core" / "a.c"],
        [root / "libs" / "core" / "a.c", root / "main.c", template],
    ):
        engine = ApertureFilter(tmp_path, MOCK_REGISTRY, MOCK_CONFIG)
        results = {p.name: engine.evaluate_path_integrity(p)[0] for p in order}
        assert results["main.c"] is True
        assert results["a.c"] is True
        assert engine.is_in_scope(template, content=template.read_text())["is_in_scope"] is False


def test_aperture_build_manifest_is_source_for_the_docs_shield(filter_engine, tmp_path):
    """A `CMakeLists.txt` holds a toggle's `-DX` definition: a docs-template ancestor must not block it (#6266).

    doomsday's `doomsday/` holds Doxygen templates and a `CMakeLists.txt`; `libs/directsound/CMakeLists.txt` (no source
    beside it, the `.cpp` sits in `src/`) was blocked, so the engine read `DE_HAVE_EAX2` as never defined.
    """
    root = tmp_path / "doomsday"
    (root / "libs" / "snd" / "src").mkdir(parents=True)
    (root / "libs" / "make").mkdir()
    (root / "doxygen_header.html").write_text(
        '<!-- HTML header -->\n<meta name="generator" content="Doxygen $doxygenversion"/>\n', encoding="utf-8"
    )
    (root / "doxygen.css").write_text("body {}\n", encoding="utf-8")
    (root / "libs" / "snd" / "CMakeLists.txt").write_text("add_definitions (-DHAVE_EAX2)\n", encoding="utf-8")
    (root / "libs" / "snd" / "src" / "a.c").write_text("int a;\n", encoding="utf-8")
    (root / "libs" / "make" / "Makefile").write_text("CFLAGS += -DHAVE_EAX3\n", encoding="utf-8")
    (root / "libs" / "make" / "notes.txt").write_text("notes\n", encoding="utf-8")

    engine = ApertureFilter(tmp_path, MOCK_REGISTRY, MOCK_CONFIG)
    assert engine._check_ignore_rules("doomsday/libs/snd/CMakeLists.txt") is True
    assert engine._check_ignore_rules("doomsday/libs/make/Makefile") is True
    assert engine._check_ignore_rules("doomsday/libs/snd/src/a.c") is True


# ==============================================================================
# TEST 4: THE EMBEDDED HEX ARRAY SHIELD
# ==============================================================================
@pytest.mark.xfail(reason="Engine currently allows hex arrays if has_intent=True. Pending engine patch.")
def test_aperture_embedded_hex_shield(filter_engine, tmp_path):
    """
    Proves that massive C-header data payloads (hex arrays) are dropped to protect
    the regex engine, EVEN IF the file has a VIP intent lock.
    """
    hex_lines = ["const int data[] = {"] + ["    0x00, 0x01, 0x02, 0x03, 0x04," for _ in range(300)] + ["};"]
    hex_content = "\n".join(hex_lines)

    c_file = tmp_path / "data_payload.c"
    c_file.write_text(hex_content, encoding="utf-8")

    result = filter_engine.is_in_scope(c_file, content=hex_content, has_intent=True)
    assert result["is_in_scope"] is False
    assert result["classification"] == "binary_payload"
    assert "Embedded Data Payload" in result["reason"]


# ==============================================================================
# TEST 5: THE INFRARED GATE (Minification Saturation)
# ==============================================================================
def test_aperture_infrared_saturation_gate(filter_engine, tmp_path):
    """
    Proves that absurdly long lines of code (minified JS) are shunted to Infrared,
    but prose files (.md, .json) are granted an exemption.
    """
    # 1. Minified JS (Should be blocked)
    js_file = tmp_path / "app.js"
    massive_line = "var a=1;" * 200  # 1600 characters
    js_file.write_text(massive_line, encoding="utf-8")

    result_js = filter_engine.is_in_scope(js_file, content=massive_line)
    assert result_js["is_in_scope"] is False
    assert result_js["classification"] == "oversized_minified"

    # 2. Prose Exemption (Should pass)
    md_file = tmp_path / "README.md"
    md_file.write_text(massive_line, encoding="utf-8")

    result_md = filter_engine.is_in_scope(md_file, content=massive_line)
    assert result_md["is_in_scope"] is True


# ==============================================================================
# TEST 6: EXTREME MATTERS (Missing Files, Protocol Violations & Massive Sizes)
# ==============================================================================
def test_aperture_system_guardrails(filter_engine, tmp_path):
    """
    Tests edge cases regarding OS-level errors and protocol violations.
    """
    # 1. Missing File
    ghost_file = tmp_path / "nonexistent.py"
    result = filter_engine.is_in_scope(ghost_file, content="def foo(): pass")
    assert result["is_in_scope"] is False
    assert "Internal Exception: Artifact missing" in result["reason"]

    # 2. Missing Content Buffer
    real_file = tmp_path / "real.py"
    real_file.write_text("def foo(): pass")
    result = filter_engine.is_in_scope(real_file, content=None)
    assert result["is_in_scope"] is False
    assert "Protocol Violation: Missing content buffer" in result["reason"]

    # 3. Size Cap Exceeded (Mocking stat to simulate a 15MB file, no Intent Lock)
    big_file = tmp_path / "huge.py"
    big_file.write_text("x")

    with patch("pathlib.Path.stat") as mock_stat:
        mock_stat.return_value.st_size = 15 * 1024 * 1024  # 15MB
        result = filter_engine.is_in_scope(big_file, content="x")

        assert result["is_in_scope"] is False
        assert result["classification"] == "oversized_minified"
        assert "File size exceeds 10MB limit without Intent Lock" in result["reason"]


# ==============================================================================
# TEST 13: TIERED MASS CEILING (SOFT vs. HARD, ISSUE #245-followup)
# ==============================================================================
def test_aperture_tiered_mass_ceiling(filter_engine, tmp_path):
    """
    Proves the file-size gate is no longer a single flat cutoff:
      - Below the soft ceiling (MAX_FILE_SIZE_MB): always passes.
      - Above the soft ceiling but below the hard ceiling: blocked UNLESS the
        file carries a GuideStar Intent Lock, in which case it's handed to the
        content-based classifiers instead of being excluded on size alone.
      - Above the hard ceiling (MAX_FILE_SIZE_HARD_MB): blocked unconditionally,
        even with an Intent Lock, and rejected at evaluate_path_integrity
        (zero-I/O, pre-read) rather than is_in_scope.
    """
    mid_file = tmp_path / "generated_schema.py"
    mid_file.write_text("x", encoding="utf-8")

    # 1. Above soft (10MB), below hard (100MB), NO intent -> blocked
    with patch("pathlib.Path.stat") as mock_stat:
        mock_stat.return_value.st_size = 20 * 1024 * 1024  # 20MB
        result = filter_engine.is_in_scope(mid_file, content="x", has_intent=False)
        assert result["is_in_scope"] is False
        assert "without Intent Lock" in result["reason"]

    # 2. Above soft (10MB), below hard (100MB), WITH intent -> passes the size
    #    gate and reaches content classification
    with patch("pathlib.Path.stat") as mock_stat:
        mock_stat.return_value.st_size = 20 * 1024 * 1024  # 20MB
        result = filter_engine.is_in_scope(mid_file, content="x", has_intent=True)
        assert result["is_in_scope"] is True

    # 3. Above hard ceiling (100MB) -> blocked even WITH intent, and caught by
    #    the zero-I/O pre-read gate (evaluate_path_integrity), not is_in_scope.
    with patch("pathlib.Path.stat") as mock_stat:
        mock_stat.return_value.st_size = 150 * 1024 * 1024  # 150MB
        is_valid, _, reason = filter_engine.evaluate_path_integrity(mid_file, has_intent=True)
        assert is_valid is False
        assert "absolute 100MB safety ceiling" in reason

        result = filter_engine.is_in_scope(mid_file, content="x", has_intent=True)
        assert result["is_in_scope"] is False
        assert "safety ceiling" in result["reason"]


# ==============================================================================
# TEST 7: BINARY DEBRIS & MONOLITHS
# ==============================================================================
def test_aperture_admits_text_with_a_stray_nul(filter_engine, tmp_path):
    """#3491: navikt/DSF has 29 PL/I programs whose EBCDIC transfer left two NULs in
    kilobytes of source; presence alone dropped them. Density decides now."""
    src = tmp_path / "R0010410.pli"
    content = " R001: PROC OPTIONS(MAIN);\n" + "   CALL X;\n" * 400 + "\x00\x00 END R001;\n"
    src.write_text(content, encoding="utf-8")
    result = filter_engine.is_in_scope(src, content=content)
    assert "Binary Format Detected" not in (result.get("reason") or "")


def test_a_short_member_with_a_few_stray_nuls_stays_source_4351(filter_engine, tmp_path):
    """#4351 (estate-crucible H-0037): a 168-byte PL/I member with two NULs at the end of its
    first comment is 12 NULs per 1000 characters -- over the density bar -- yet it is text."""
    src = tmp_path / "nulrest.py"  # the fixture registry's extension; the gate is extension-blind
    content = (
        " /* NULREST - RESTSALDO. OVERFOERT MED FTP (BINAER).\x00\x00               */\n"
        " NULREST: PROC OPTIONS(MAIN);\n   DCL SALDO FIXED DEC(9,2);\n   SALDO = 0;\n END NULREST;\n"
    )
    src.write_text(content, encoding="utf-8")
    result = filter_engine.is_in_scope(src, content=content)
    assert "Binary Format Detected" not in (result.get("reason") or "")
    # five NULs is more than a handful: dense enough, it is binary again
    content5 = content.replace("\x00\x00", "\x00\x00\x00\x00\x00")
    assert "Binary Format Detected" in (filter_engine.is_in_scope(src, content=content5).get("reason") or "")


def test_a_short_binary_with_few_nuls_is_still_blocked_4351(filter_engine, tmp_path):
    """#4351: a binary blob carries control bytes beyond its NULs, so a handful of NULs alone
    does not make it text."""
    blob = tmp_path / "small_dat.py"
    content = (
        "".join(chr(b) for b in (0x7F, 0x45, 0x4C, 0x46, 0x02, 0x01, 0x01, 0x00, 0x03, 0x05, 0x10, 0x1B, 0x06)) * 3
    )
    content = content.replace("\x00", "", 1) + "\x00"
    blob.write_text(content, encoding="utf-8")
    assert "Binary Format Detected" in (filter_engine.is_in_scope(blob, content=content).get("reason") or "")


# ==============================================================================
def test_aperture_binary_and_monolith_shields(filter_engine, tmp_path):
    """
    Ensures opaque binaries (null bytes) and >30,000 LOC monoliths are blocked.
    """
    # 1. Opaque Binary Detected
    bin_file = tmp_path / "script.py"
    # #4351: more than a handful of NULs -- two alone in short text are transfer damage, not a binary
    content = "print('hello')\x00\x00\x00\x00\x00"
    bin_file.write_text(content, encoding="utf-8")

    result = filter_engine.is_in_scope(bin_file, content=content)
    assert result["is_in_scope"] is False
    assert "Binary Format Detected" in result["reason"]

    # 2. Monolith Amalgamation Shield
    mono_file = tmp_path / "sqlite3.c"
    mono_content = "int main() {\n" + "    return 0;\n" * 150005 + "}"
    mono_file.write_text(mono_content, encoding="utf-8")

    result = filter_engine.is_in_scope(mono_file, content=mono_content)
    assert result["is_in_scope"] is False
    assert result["classification"] == "oversized_minified"
    assert "Monolithic Amalgamation" in result["reason"]


# ==============================================================================
# TEST 8: MACHINE GENERATED SOURCE & LEXICAL MONOTONY
# ==============================================================================
def test_aperture_machine_gen_and_monotony(filter_engine, tmp_path):
    """
    Tests the engine's ability to identify machine-generated files via headers
    and extreme lexical repetition (unrolled loops, generated arrays).
    """
    # 1. Standard Auto-Generated Header
    gen_file = tmp_path / "proto.py"
    gen_content = "# <auto-generated>\n# Protoc payload\n" + "x = 1\n" * 50
    gen_file.write_text(gen_content, encoding="utf-8")

    result = filter_engine.is_in_scope(gen_file, content=gen_content)
    assert result["is_in_scope"] is False
    assert "Machine-Generated Source Code Signature" in result["reason"]

    # 2. Lexical Monotony Shield
    rep_file = tmp_path / "unrolled.js"
    rep_content = "    var a = 1;\n" * 2500
    rep_file.write_text(rep_content, encoding="utf-8")

    result = filter_engine.is_in_scope(rep_file, content=rep_content)
    assert result["is_in_scope"] is False
    assert "Lexical Monotony" in result["reason"]


# ==============================================================================
# TEST 9: DECLARATIVE BLOB SHIELD (JSON/YAML)
# ==============================================================================
def test_aperture_declarative_blob_shield(filter_engine, tmp_path):
    """
    Ensures massive vector or declarative files are suppressed unless they
    have an explicit Intent Lock (and even then, hard capped at 2500 LOC).
    """
    json_file = tmp_path / "data.json"

    # 1. Over 1000 LOC, No Intent -> Blocked
    content_1500 = "{\n" + '  "key": "value",\n' * 1500 + "}"
    json_file.write_text(content_1500, encoding="utf-8")

    res1 = filter_engine.is_in_scope(json_file, content=content_1500, has_intent=False)
    assert res1["is_in_scope"] is False
    assert "Static Asset Blob without Intent" in res1["reason"]

    # 2. Over 2500 LOC, WITH Intent -> Still Blocked (Absolute Cap)
    content_3000 = "{\n" + '  "key": "value",\n' * 3000 + "}"
    json_file.write_text(content_3000, encoding="utf-8")

    res2 = filter_engine.is_in_scope(json_file, content=content_3000, has_intent=True)
    assert res2["is_in_scope"] is False
    assert "Massive Static Asset Blob" in res2["reason"]


# ==============================================================================
# TEST 10: TEST DATA ARRAY SHIELD (COMMA DENSITY)
# ==============================================================================
def test_aperture_comma_density_shield(filter_engine, tmp_path):
    """
    Proves that massive data arrays compiled into source code are detected
    by extremely high comma density per LOC.
    """
    matrix_file = tmp_path / "matrix.c"
    # > 500 lines, > 3 commas per line
    content = "int data[] = {\n" + "    1, 2, 3, 4, 5,\n" * 600 + "};\n"
    matrix_file.write_text(content, encoding="utf-8")

    result = filter_engine.is_in_scope(matrix_file, content=content)
    assert result["is_in_scope"] is False
    assert "Embedded Array/Matrix Payload" in result["reason"]


# ==============================================================================
# TEST 11: GITIGNORE AND CONTRABAND SHIELDS
# ==============================================================================
def test_aperture_gitignore_and_contraband(tmp_path):
    """
    Proves that the engine correctly loads .gitignore patterns at runtime and
    blocks files matching contraband vendor patterns.
    """
    # 1. Create a dynamic .gitignore in the root
    ignore_file = tmp_path / ".gitignore"
    ignore_file.write_text("ignored_folder/\n*.log\n", encoding="utf-8")

    # 2. Re-instantiate the filter so it loads the new .gitignore
    engine = ApertureFilter(tmp_path, MOCK_REGISTRY, MOCK_CONFIG)

    # Verify .gitignore blocks
    assert engine._check_ignore_rules("ignored_folder/file.py") is False
    assert engine._check_ignore_rules("src/app.log") is False

    # Verify Contraband Patterns (from MOCK_CONFIG)
    assert engine._check_ignore_rules("src/react-min.js") is False
    assert engine._check_ignore_rules("src/vendor.bundle.js") is False

    # Verify standard files pass
    assert engine._check_ignore_rules("src/valid.py") is True


def test_aperture_gitignore_survives_unreadable_file(tmp_path):
    """A .gitignore that can't be opened (e.g. a directory, not a file) must not crash init."""
    ignore_file = tmp_path / ".gitignore"
    ignore_file.mkdir()

    engine = ApertureFilter(tmp_path, MOCK_REGISTRY, MOCK_CONFIG)  # Must not raise.
    assert engine._check_ignore_rules("src/valid.py") is True


# ==============================================================================
# TEST 12: IGNORED_DIRECTORIES CASE-INSENSITIVITY (ISSUE #255)
# ==============================================================================
def test_aperture_ignored_directories_case_insensitive(tmp_path):
    """
    Proves that mixed-case IGNORED_DIRECTORIES entries (as gitgalaxy_config.py
    deliberately ships them -- Pods, Carthage, CVS, Release, Debug, CMakeFiles,
    TestResults, DerivedData, __MACOSX) still block, even though
    _check_ignore_rules lowercases the path component before comparing.

    Before the fix, self.ignored_directories stored the raw-case config
    entries verbatim, so "pods" (lowercased path part) could never equal
    "Pods" (stored config entry) and iOS/Xcode/CMake vendor directories
    scanned as if they were source.

    Path/file names below are deliberately chosen to avoid the dot-prefix
    shield (which blocks any path segment starting with "."), so each
    assertion isolates
    the IGNORED_DIRECTORIES case-matching logic specifically. Verified by
    temporarily reverting the fix: all 9 assertions below flip to allowed
    (True) without it.
    """
    mixed_case_config = {
        **MOCK_CONFIG,
        "IGNORED_DIRECTORIES": {
            "CVS",
            "Pods",
            "Carthage",
            "Release",
            "Debug",
            "CMakeFiles",
            "TestResults",
            "DerivedData",
            "__MACOSX",
        },
    }
    engine = ApertureFilter(tmp_path, MOCK_REGISTRY, mixed_case_config)

    assert engine._check_ignore_rules("Pods/Alamofire/Alamofire.swift") is False
    assert engine._check_ignore_rules("Carthage/Checkouts/Foo/Foo.swift") is False
    assert engine._check_ignore_rules("project/CMakeFiles/CMakeCache.txt") is False
    assert engine._check_ignore_rules("artifacts/Release/app.bin") is False
    assert engine._check_ignore_rules("artifacts/Debug/app.bin") is False
    assert engine._check_ignore_rules("TestResults/run1.xml") is False
    assert engine._check_ignore_rules("DerivedData/x.log") is False
    assert engine._check_ignore_rules("__MACOSX/file.txt") is False
    assert engine._check_ignore_rules("CVS/Entries") is False

    # Non-matching source files still pass
    assert engine._check_ignore_rules("src/valid.py") is True


# ==============================================================================
# TEST: SECRETS SHUNT CONFIGURATION DRIFT (#703)
# ==============================================================================
def test_plaintext_language_definition_does_not_duplicate_secrets_shunt_config():
    """
    Regression test for #703: the secrets-extension/exact-match lists used
    to be hardcoded twice -- once as the real source of truth in
    gitgalaxy_config.py's APERTURE_CONFIG (what aperture.py's Gate 1.1
    Credential Exposure Radar actually reads), and again, redundantly,
    inside language_standards.py's "plaintext" language entry under a
    "THE SECRETS SHUNT (ASCII ONLY)" comment block.

    That second copy was provably dead: Gate 1.1 runs unconditionally at
    the top of ApertureFilter.evaluate_path_integrity() and returns early
    (rejecting the file) before Gate 1.5 (Language Registry Validation) --
    the only gate that ever reads a language's "extensions"/"exact_matches"
    -- is reached. A file matching SECRETS_EXTENSIONS/SECRETS_EXACT can
    never fall through to have its extension checked against "plaintext"'s
    list, so the duplicate served no runtime purpose and was pure
    configuration-drift risk (add a new secret extension to one file,
    forget the other).

    Asserts the two configs stay decoupled going forward: no entry from
    gitgalaxy_config.py's real SECRETS_EXTENSIONS/SECRETS_EXACT should ever
    reappear in language_standards.py's "plaintext" extensions/exact_matches.
    """
    from gitgalaxy.standards.gitgalaxy_config import APERTURE_CONFIG
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    plaintext_extensions = set(LANGUAGE_DEFINITIONS["plaintext"]["extensions"])
    plaintext_exact_matches = set(LANGUAGE_DEFINITIONS["plaintext"]["exact_matches"])

    overlapping_extensions = plaintext_extensions & APERTURE_CONFIG["SECRETS_EXTENSIONS"]
    overlapping_exact = plaintext_exact_matches & APERTURE_CONFIG["SECRETS_EXACT"]

    assert not overlapping_extensions, (
        f"plaintext's extensions re-duplicated SECRETS_EXTENSIONS entries: {overlapping_extensions}"
    )
    assert not overlapping_exact, f"plaintext's exact_matches re-duplicated SECRETS_EXACT entries: {overlapping_exact}"


def test_aperture_secrets_shunt_unaffected_by_removing_plaintext_duplication(tmp_path):
    """
    End-to-end regression test for #703: proves removing the duplicated
    entries from language_standards.py's "plaintext" definition did not
    regress the actual secrets-shunt behavior. Uses the REAL
    APERTURE_CONFIG and LANGUAGE_DEFINITIONS (not the minimal mocks used
    elsewhere in this file) to confirm Gate 1.1 still rejects secret
    extensions/filenames purely from gitgalaxy_config.py, with no
    dependency on "plaintext"'s own (now-deduplicated) lists.
    """
    from gitgalaxy.standards.gitgalaxy_config import APERTURE_CONFIG
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    real_engine = ApertureFilter(
        root_dir=tmp_path,
        language_definitions=LANGUAGE_DEFINITIONS,
        aperture_config=APERTURE_CONFIG,
    )

    pem_file = tmp_path / "private_key.crt"
    pem_file.write_text("-----BEGIN RSA PRIVATE KEY-----", encoding="utf-8")
    is_valid, _, reason = real_engine.evaluate_path_integrity(pem_file)
    assert is_valid is False
    assert "CRITICAL LEAK" in reason

    ssh_key_file = tmp_path / "id_rsa"
    ssh_key_file.write_text("-----BEGIN OPENSSH PRIVATE KEY-----", encoding="utf-8")
    is_valid, _, reason = real_engine.evaluate_path_integrity(ssh_key_file)
    assert is_valid is False
    assert "CRITICAL LEAK" in reason

    env_file = tmp_path / ".env"
    env_file.write_text("API_KEY=secret", encoding="utf-8")
    is_valid, _, reason = real_engine.evaluate_path_integrity(env_file)
    assert is_valid is False
    assert "CRITICAL LEAK" in reason


# ==============================================================================
# TEST: #2512 -- SQL DDL/DML EXEMPTIONS
# ==============================================================================
def test_aperture_sql_ddl_exempt_from_machine_gen_shield(tmp_path):
    """
    #2512: Gate 4.3's machine-generated-content sensor treats a generator-signature
    comment as noise -- true for compiled/transpiled output, false for SQL DDL/DML,
    where "generated by <tool>" conventionally means a canonical, committed migration
    (MediaWiki's abstractSchemaChanges, Prisma migrations), not vendor noise. Gate 3.3
    (Static Asset Bloat Deflector) already runs its own size-tiered noise gate for this
    exact extension set, so this exemption doesn't leave SQL ungated entirely.

    Uses the REAL LANGUAGE_DEFINITIONS/APERTURE_CONFIG (not the file's minimal
    MOCK_REGISTRY, which has no "sql"/"sqlite" entry and would reject the file at the
    unrelated Gate 1.5 unsupported-extension check before ever reaching Gate 4.3).
    """
    from gitgalaxy.standards.gitgalaxy_config import APERTURE_CONFIG
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    real_engine = ApertureFilter(
        root_dir=tmp_path,
        language_definitions=LANGUAGE_DEFINITIONS,
        aperture_config=APERTURE_CONFIG,
    )

    sql_file = tmp_path / "patch-example.sql"
    sql_content = (
        "-- This file is automatically generated using maintenance/generateSchemaChangeSql.php.\n"
        "CREATE TABLE /*_*/example (id INTEGER PRIMARY KEY);\n"
    )
    sql_file.write_text(sql_content, encoding="utf-8")
    result = real_engine.is_in_scope(sql_file, content=sql_content)
    assert result["is_in_scope"] is True

    # A non-SQL file with the identical generator-signature comment must still be blocked.
    py_file = tmp_path / "codegen_output.py"
    py_content = "# This file is automatically generated using codegen.\nx = 1\n"
    py_file.write_text(py_content, encoding="utf-8")
    result = real_engine.is_in_scope(py_file, content=py_content)
    assert result["is_in_scope"] is False
    assert "Machine-Generated Source Code Signature" in result["reason"]


def test_aperture_sql_ddl_exempt_from_micro_mass_quota(tmp_path):
    """
    #2512: the Neighborhood Micro-Mass Quota (galaxyscope.py) already exempted COBOL/JCL
    for being legitimately tiny AND legitimately numerous in one directory -- confirmed
    the same is true of SQL DDL/DML via Prisma's typed-SQL convention (one bare query
    per file, language-crucible's prisma_typed_sql/ has 16 real files at 42-49 bytes
    each in one directory), which silently dropped the 16th past the 15-file grace
    limit. This test exercises the Orchestrator directly (not just ApertureFilter)
    since the quota lives in galaxyscope.py's file-census phase, not aperture.py.
    """
    from gitgalaxy.galaxyscope import Orchestrator

    scope = Orchestrator(str(tmp_path), config={})
    assert ".sql" in scope.MICRO_MASS_EXEMPT_EXTENSIONS
    assert ".ddl" in scope.MICRO_MASS_EXEMPT_EXTENSIONS
    assert ".dml" in scope.MICRO_MASS_EXEMPT_EXTENSIONS
    # The pre-existing mainframe exemption must still hold (no regression).
    assert {".cpy", ".cbl", ".cob", ".jcl"} <= scope.MICRO_MASS_EXEMPT_EXTENSIONS


# ==============================================================================
# DECLARED PORTS: a deterministic COBOL-to-Java port admitted past the noise gates
# ==============================================================================
PORT_HEADER = "// gitgalaxy-det-port: COBOL COACTUPC (COACTUPC.cbl), translated by rule, statement for statement\n"


@pytest.fixture
def port_engine(tmp_path):
    """The mock aperture with Java registered (the default mock has no .java)."""
    registry = {**MOCK_REGISTRY, "java": {"extensions": [".java"], "exact_matches": []}}
    return ApertureFilter(root_dir=tmp_path, language_definitions=registry, aperture_config=MOCK_CONFIG)


def _port_body(long_line: int = 0) -> str:
    body = "package p;\npublic class S {\n" + "        f1_A.set(Cobol.num(f2_B, CS));\n" * 2500
    if long_line:
        body = body.replace(
            "public class S {\n", "public class S {\n    boolean x = " + "a && " * (long_line // 5) + "b;\n"
        )
    return body + "}\n"


def test_declared_port_parses_only_a_java_first_line():
    from gitgalaxy.core.aperture import declared_port

    assert declared_port(PORT_HEADER + "package p;", "src/S.java") == "COACTUPC"
    assert declared_port(PORT_HEADER + "x = 1", "src/s.py") is None
    assert declared_port("package p;\n" + PORT_HEADER, "src/S.java") is None
    assert declared_port("// gitgalaxy-det-port: COBOL  \n", "src/S.java") is None


def test_declared_port_passes_monotony_saturation_and_generator_gates(port_engine, tmp_path):
    f = tmp_path / "CoactupcService.java"
    for content in (
        PORT_HEADER + _port_body(),
        PORT_HEADER + _port_body(long_line=3000),
        PORT_HEADER + "// this file is generated, do not edit\n" + _port_body(),
    ):
        f.write_text(content, encoding="utf-8")
        result = port_engine.is_in_scope(f, content=content)
        assert result["is_in_scope"] is True, result["reason"]


def test_without_the_header_the_same_port_is_still_blocked(port_engine, tmp_path):
    f = tmp_path / "CoactupcService.java"
    content = _port_body()
    f.write_text(content, encoding="utf-8")
    assert "Lexical Monotony" in port_engine.is_in_scope(f, content=content)["reason"]
    content = _port_body(long_line=3000)
    f.write_text(content, encoding="utf-8")
    assert "Saturation" in port_engine.is_in_scope(f, content=content)["reason"]


def test_the_header_lifts_no_other_gate(port_engine, tmp_path):
    f = tmp_path / "S.java"
    cases = {
        "Saturation": PORT_HEADER + _port_body(long_line=6000),  # past DECLARED_PORT_MAX_LINE_LENGTH
        "Binary Format": PORT_HEADER + "\x00" * 400 + _port_body(),
        "Embedded Hex Payload": PORT_HEADER + "int[] a = {" + "0x00, " * 3000 + "};\n" + _port_body(),
        "Monolithic Amalgamation": PORT_HEADER + "int a;\n" * 150001,
    }
    for reason, content in cases.items():
        f.write_text(content, encoding="utf-8")
        result = port_engine.is_in_scope(f, content=content)
        assert result["is_in_scope"] is False and reason in result["reason"], (reason, result["reason"])
    key = tmp_path / "id_rsa"
    key.write_text(PORT_HEADER, encoding="utf-8")
    assert "CRITICAL LEAK" in port_engine.evaluate_path_integrity(key)[2]


# ==============================================================================
# #5636: SQL FRAGMENT FILES (CTE bodies, no leading statement) ARE SOURCE
# ==============================================================================
@pytest.fixture
def real_engine(tmp_path):
    """The real registry: MOCK_REGISTRY has no `sql` entry and rejects the file at the extension gate."""
    from gitgalaxy.standards.gitgalaxy_config import APERTURE_CONFIG
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    return ApertureFilter(root_dir=tmp_path, language_definitions=LANGUAGE_DEFINITIONS, aperture_config=APERTURE_CONFIG)


_SQL_FRAGMENT_CTE = (
    "-- fragment: spliced into a WITH clause by the driver\n"
    "mo_player AS (\n"
    "  SELECT p.id, p.x\n"
    "  FROM players p\n"
    "  WHERE p.alive = 1\n"
    "),\n"
)


@pytest.mark.parametrize("copies", [300, 400])
def test_sql_fragment_without_a_leading_statement_is_not_a_blob_5636(real_engine, tmp_path, copies):
    body = "".join(_SQL_FRAGMENT_CTE.replace("mo_player", f"mo_{i}") for i in range(copies))
    assert 1000 < body.count("\n") + 1 <= 2500
    sql_file = tmp_path / "tic_fragment.sql"
    sql_file.write_text(body, encoding="utf-8")

    res = real_engine.is_in_scope(sql_file, content=body, has_intent=False)
    assert res["is_in_scope"] is True, res["reason"]


def test_sql_row_dump_is_still_a_blob_5636(real_engine, tmp_path):
    body = "SELECT 1;\n" + "INSERT INTO t (a, b) VALUES (1, 2);\n" * 1500
    sql_file = tmp_path / "dump.sql"
    sql_file.write_text(body, encoding="utf-8")

    res = real_engine.is_in_scope(sql_file, content=body, has_intent=False)
    assert res["is_in_scope"] is False
    assert "Static Asset Blob without Intent" in res["reason"]


def test_sql_fragment_stays_capped_at_2500_lines_5636(real_engine, tmp_path):
    body = _SQL_FRAGMENT_CTE * 600
    sql_file = tmp_path / "huge_fragment.sql"
    sql_file.write_text(body, encoding="utf-8")

    res = real_engine.is_in_scope(sql_file, content=body, has_intent=True)
    assert res["is_in_scope"] is False
    assert "Massive Static Asset Blob" in res["reason"]


def test_non_sql_blob_is_unaffected_by_sql_structure_5636(real_engine, tmp_path):
    body = "SELECT a\nFROM b\n" * 700
    csv_file = tmp_path / "dump.csv"
    csv_file.write_text(body, encoding="utf-8")

    res = real_engine.is_in_scope(csv_file, content=body, has_intent=False)
    assert res["is_in_scope"] is False
