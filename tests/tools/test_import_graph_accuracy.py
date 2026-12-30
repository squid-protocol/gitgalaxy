"""import_graph_accuracy.py: the parser side resolves each language's imports by
the language's own rule, and the gate reads a DROP as a regression."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import import_graph_accuracy as iga


def _group(tmp_path, files):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return iga.Group(files, tmp_path)


def test_python_absolute_import_needs_a_source_root(tmp_path):
    # `import types` is the stdlib, not pkg/types.py (that file is `pkg.types`).
    g = _group(tmp_path, {"pkg/__init__.py": "", "pkg/types.py": "", "src/app/__init__.py": "", "src/app/core.py": ""})
    assert g.python_module("types") == set()
    assert g.python_module("pkg.types") == {"pkg/types.py"}
    assert g.python_module("app.core") == {"src/app/core.py"}  # src/ is a root: it is not a package
    assert g.python_module("app") == {"src/app/__init__.py"}


def test_python_statements_resolve_from_and_relative_forms(tmp_path):
    g = _group(tmp_path, {"pkg/__init__.py": "", "pkg/a.py": "", "pkg/b.py": ""})
    src = b"import pkg.a\nfrom pkg import b\nfrom . import a\nfrom .b import x\nimport os\n"
    sets = iga.python_imports(src, "pkg/c.py", g)
    assert sets == [{"pkg/a.py"}, {"pkg/__init__.py", "pkg/b.py"}, {"pkg/a.py"}, {"pkg/b.py"}, set()]


def test_regressions_read_a_drop_and_skip_thin_languages():
    base = {
        "python": {"imports": 100, "engine_edges": 90, "precision_pct": 90.0, "recall_pct": 60.0},
        "rust": {"imports": 2, "engine_edges": 1, "precision_pct": 100.0, "recall_pct": 50.0},
    }
    assert iga.regressions({"python": {"precision_pct": 89.6, "recall_pct": 60.0}, "rust": {}}, base) == []
    assert iga.regressions({"python": {"precision_pct": 89.0, "recall_pct": 61.0}, "rust": {}}, base) == [
        "python: precision_pct 90.0 -> 89.0"
    ]
    assert iga.regressions({"rust": {}}, base) == ["python: no longer measured (baseline had 100 resolvable imports)"]


def test_score_counts_statements_and_edges_against_the_resolved_sets(tmp_path):
    files = {"pkg/__init__.py": "", "pkg/a.py": "import pkg.b\nimport pkg.c\n", "pkg/b.py": "", "pkg/c.py": ""}
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
    langs = {rel: "python" for rel in files}
    # engine: one right edge (a -> b), one wrong edge (a -> __init__), c missed
    edges = {("pkg/a.py", "pkg/b.py"), ("pkg/a.py", "pkg/__init__.py")}
    r = iga.score_group(tmp_path, langs, edges, ("python",))["python"]
    assert (r["imports"], r["found"], r["edges"], r["correct"]) == (2, 1, 2, 1)


def test_manifest_pins_every_scored_language_to_a_full_commit():
    repos = json.loads(iga.MANIFEST.read_text())["repos"]
    assert {e["language"] for e in repos} == set(iga.LANGS)
    assert all(len(e["commit"]) == 40 and set(e["commit"]) <= set("0123456789abcdef") for e in repos)


needs_ts = pytest.mark.skipif(
    importlib.util.find_spec("tree_sitter_language_pack") is None, reason="tree-sitter-language-pack not installed"
)


@needs_ts
def test_go_uses_the_module_path_from_go_mod(tmp_path):
    g = _group(tmp_path, {"go.mod": "module example.com/m\n\ngo 1.21\n", "m.go": "", "sub/x.go": "", "sub/y.go": ""})
    g.files.discard("go.mod")  # a scan does not record go.mod; the rule reads it from disk
    src = b'package doc\nimport (\n "example.com/m"\n "example.com/m/sub"\n "fmt"\n)\n'
    assert iga.go_imports(src, "doc/d.go", g) == [{"m.go"}, {"sub/x.go", "sub/y.go"}, set()]


@needs_ts
def test_c_quoted_include_prefers_the_including_directory(tmp_path):
    g = _group(tmp_path, {"src/unix/internal.h": "", "src/win/internal.h": "", "include/uv.h": ""})
    src = b'#include "internal.h"\n#include <uv.h>\n#include <stdio.h>\n'
    assert iga.c_imports("c")(src, "src/unix/core.c", g) == [{"src/unix/internal.h"}, {"include/uv.h"}, set()]


@needs_ts
def test_tsconfig_paths_alias_resolves_to_the_file_it_names(tmp_path):
    """#8962: zod's docs app imports `@/components/tabs` through tsconfig `"@/*": ["./*"]`; that is a real edge, not a package."""
    g = _group(
        tmp_path,
        {
            "app/tsconfig.json": '{"compilerOptions": {"paths": {"@/*": ["./*"], "@/.source": ["./.source/index.ts"]}}}',
            "app/components/tabs.tsx": "",
            "app/loaders/index.ts": "",
            "app/page/page.tsx": "",
            "other/page.ts": "",
        },
    )
    src = b'import T from "@/components/tabs";\nimport L from "@/loaders";\nimport G from "@/.source";\nimport r from "react";\n'
    sets = iga.js_imports("typescript")(src, "app/page/page.tsx", g)
    assert sets == [
        {"app/components/tabs.tsx"},
        {"app/loaders/index.ts"},
    ]  # a generated target and a package are not scored
    assert (
        iga.js_imports("typescript")(b'import T from "@/components/tabs";', "other/page.ts", g) == []
    )  # no config governs it


@needs_ts
def test_tsconfig_paths_comments_baseurl_extends_and_the_longest_prefix(tmp_path):
    g = _group(
        tmp_path,
        {
            "tsconfig.base.json": '{\n  // shared\n  "compilerOptions": {"paths": {"@lib/*": ["./wrong/*"],},},\n}',
            "tsconfig.json": '{"extends": "./tsconfig.base.json", /* own */ "compilerOptions": {"baseUrl": "src", "paths": {"@/*": ["*"], "@/ui/*": ["ui-kit/*"]}}}',
            "src/util.ts": "",
            "src/ui-kit/button.ts": "",
            "src/ui/button.ts": "",
            "src/main.ts": "",
        },
    )
    sets = iga.js_imports("typescript")(
        b'import u from "@/util";\nimport b from "@/ui/button";\nimport x from "@lib/y";\n', "src/main.ts", g
    )
    # baseUrl is src; a child's `paths` replace the parent's (so @lib/* is gone); the longest matching prefix wins (@/ui/* over @/*)
    assert sets == [{"src/util.ts"}, {"src/ui-kit/button.ts"}]


@needs_ts
def test_a_config_without_paths_leaves_bare_specifiers_unscored(tmp_path):
    g = _group(tmp_path, {"tsconfig.json": '{"compilerOptions": {"strict": true}}', "a.ts": "", "components/x.ts": ""})
    assert (
        iga.js_imports("typescript")(b'import x from "components/x";', "a.ts", g) == []
    )  # no baseUrl, no paths: a package name


@needs_ts
def test_typescript_esm_js_spelling_resolves_to_the_ts_source(tmp_path):
    g = _group(tmp_path, {"src/a.ts": "", "src/lib/index.ts": ""})
    src = b'import { a } from "./a.js";\nexport * from "./lib";\nimport z from "zod";\n'
    assert iga.js_imports("typescript")(src, "src/main.ts", g) == [{"src/a.ts"}, {"src/lib/index.ts"}]


@needs_ts
def test_php_resolves_use_and_trait_use_through_psr4(tmp_path):
    composer = json.dumps({"autoload": {"psr-4": {"Acme\\": "src/"}}})
    g = _group(tmp_path, {"composer.json": composer, "src/Http/Client.php": "", "src/Tools.php": ""})
    src = b"<?php\nnamespace Acme\\Http;\nuse Acme\\Tools;\nclass X {\n  use Tools;\n  use Helper;\n}\n"
    # `use Acme\Tools` and the trait `Tools` (an imported alias) both land on src/Tools.php;
    # `Helper` resolves in the current namespace (Acme\Http\Helper), which does not exist.
    assert iga.php_imports(src, "src/Http/X.php", g) == [{"src/Tools.php"}, {"src/Tools.php"}, set()]


@needs_ts
def test_rust_mod_declaration_follows_the_module_tree(tmp_path):
    g = _group(tmp_path, {"src/lib.rs": "", "src/de.rs": "", "src/lexical/mod.rs": "", "src/lexical/num.rs": ""})
    assert iga.rust_imports(b"mod de;\nmod lexical;\nmod inline { }\n", "src/lib.rs", g) == [
        {"src/de.rs"},
        {"src/lexical/mod.rs"},
    ]
    assert iga.rust_imports(b"mod num;\n", "src/lexical/mod.rs", g) == [{"src/lexical/num.rs"}]


@needs_ts
def test_rust_use_paths_follow_the_module_tree_and_cargo(tmp_path):
    # #4544: crate::/super::, a sibling crate by its package name, a re-export, std (external),
    # and `use super::*` inside an inline test module (this file: no import).
    g = _group(
        tmp_path,
        {
            "a/Cargo.toml": '[package]\nname = "a-core"\nedition = "2021"\n',
            "a/src/lib.rs": "mod geom;\npub use geom::Point;\n",
            "a/src/geom.rs": "pub struct Point;\n",
            "a/src/geom/shape.rs": "",
            "b/Cargo.toml": '[package]\nname = "b"\nedition = "2021"\n[dependencies]\na-core = { path = "../a" }\n',
            "b/src/main.rs": "",
        },
    )
    src = b"use super::Point;\nuse crate::geom::shape;\nuse std::io;\nmod tests { use super::*; }\n"
    assert iga.rust_imports(src, "a/src/geom/shape.rs", g) == [
        {"a/src/geom.rs"},
        set(),  # crate::geom::shape is this file
        set(),
        set(),
    ]
    assert iga.rust_imports(b"use a_core::Point;\n", "b/src/main.rs", g) == [{"a/src/lib.rs", "a/src/geom.rs"}]


@needs_ts
def test_rust_bin_path_is_a_crate_root(tmp_path):
    # #3798: ripgrep's `[[bin]] path = "crates/core/main.rs"` roots `crate::` for the files under it.
    g = _group(
        tmp_path,
        {
            "Cargo.toml": '[package]\nname = "rg"\nedition = "2021"\n[[bin]]\nname = "rg"\npath = "crates/core/main.rs"\n',
            "crates/core/main.rs": "mod flags;\n",
            "crates/core/flags/mod.rs": "",
            "crates/core/flags/defs.rs": "",
        },
    )
    assert iga.rust_imports(b"use crate::flags::defs;\n", "crates/core/flags/mod.rs", g) == [
        {"crates/core/flags/defs.rs"}
    ]


@needs_ts
def test_java_nested_class_import_lives_in_the_outer_class_file(tmp_path):
    g = _group(tmp_path, {"src/com/acme/TestTypes.java": "", "src/com/acme/Util.java": ""})
    src = b"import com.acme.TestTypes.BagOfPrimitives;\nimport static com.acme.Util.helper;\n"
    assert iga.java_imports(src, "src/com/acme/X.java", g) == [
        {"src/com/acme/TestTypes.java"},
        {"src/com/acme/Util.java"},
    ]


@needs_ts
def test_kotlin_and_scala_resolve_by_package_and_declared_name(tmp_path):
    # Neither language ties a file's path or name to what it declares.
    g = _group(
        tmp_path,
        {
            "src/Names.kt": "package com.acme\nfun String.asName() = this\nclass Named\n",
            "src/other/Util.kt": "package com.acme.util\n\nobject Util {\n    const val X = 1\n}\n",
            "java/com/acme/Legacy.java": "package com.acme; class Legacy {}",
            "scala/pkg.scala": "package io.circe\npackage object syntax { }\n",
            "scala/Dec.scala": "package io.circe.`export`\ncase class Exported(x: Int)\n",
            "scala/Json.scala": "package io.circe\nclass Json\nobject Decoder\n",
            "scala/Y.scala": "package io.circe\n",  # the importer: its package anchors relative imports
        },
    )
    kt = b"package x\nimport com.acme.asName\nimport com.acme.util.Util.X\nimport com.acme.util.*\nimport com.acme.Legacy\n"
    assert iga.kotlin_imports(kt, "src/X.kt", g) == [
        {"src/Names.kt"},
        {"src/other/Util.kt"},
        set(),  # import contract C7: a package wildcard is its package object's edge, and kotlin has none
        {"java/com/acme/Legacy.java"},  # a JVM language imports Java classes by Java's rule
    ]
    sc = b"package io.circe\nimport io.circe.{ Json, Decoder => D }\nimport io.circe.export.Exported\nimport syntax._\n"
    assert iga.scala_imports(sc, "scala/Y.scala", g) == [
        {"scala/Json.scala"},
        {"scala/Json.scala"},
        {"scala/Dec.scala"},  # a backquoted package segment is the plain name
        {"scala/pkg.scala"},  # relative to the enclosing package: io.circe.syntax
    ]


@needs_ts
def test_dart_package_uris_resolve_through_pubspec(tmp_path):
    g = _group(
        tmp_path,
        {
            "pkgs/http/pubspec.yaml": "name: http\n",
            "pkgs/http/lib/http.dart": "",
            "pkgs/http/lib/src/client.dart": "",
            "pkgs/web/lib/web.dart": "",
        },
    )
    src = b"import 'package:http/http.dart';\nimport 'client.dart';\nimport 'package:async/async.dart';\nimport 'dart:io';\n"
    # `package:async` is not in the repo and `dart:io` is the SDK: neither is scored
    assert iga.dart_imports(src, "pkgs/http/lib/src/base.dart", g) == [
        {"pkgs/http/lib/http.dart"},
        {"pkgs/http/lib/src/client.dart"},
    ]


@needs_ts
def test_haskell_shell_and_solidity_rules(tmp_path):
    g = _group(
        tmp_path,
        {
            "src/ShellCheck/AST.hs": "",
            "themes/powerline/powerline.base.bash": "",
            "themes/gitline/powerline.base.bash": "",
            "lib/helpers.bash": "",
            "contracts/package.json": json.dumps({"name": "@openzeppelin/contracts"}),
            "contracts/access/Ownable.sol": "",
            "contracts/utils/Context.sol": "",
        },
    )
    assert iga.haskell_imports(b"import ShellCheck.AST\nimport Data.Map\n", "src/Main.hs", g) == [
        {"src/ShellCheck/AST.hs"},
        set(),
    ]
    sh = b'source "${BASH_IT?}/themes/powerline/powerline.base.bash"\n. ./lib/helpers.bash\nsource "$HOME/.rvm/scripts/rvm"\n'
    assert iga.shell_imports(sh, "x.bash", g) == [{"themes/powerline/powerline.base.bash"}, {"lib/helpers.bash"}, set()]
    # #3641: text inside a substitution is not path text, and the script's directory is exact
    own = (
        b'source "$(dirname "${0}")/helpers.bash"\n. "${BASH_SOURCE%/*}/../themes/powerline/powerline.base.bash"\n'
        b'source "$(dirname $0)/absent.bash"\nsource "$(git rev-parse --show-toplevel)/lib/helpers.bash"\n'
    )
    assert iga.shell_imports(own, "lib/x.bash", g) == [
        {"lib/helpers.bash"},
        {"themes/powerline/powerline.base.bash"},
        set(),
        {"lib/helpers.bash"},
    ]
    sol = b'import "../utils/Context.sol";\nimport {Ownable} from "@openzeppelin/contracts/access/Ownable.sol";\nimport "forge-std/Test.sol";\n'
    assert iga.solidity_imports(sol, "contracts/access/Foo.sol", g) == [
        {"contracts/utils/Context.sol"},
        {"contracts/access/Ownable.sol"},
        set(),
    ]


@needs_ts
def test_csharp_resolves_by_namespace_and_type_never_by_path(tmp_path):
    g = _group(
        tmp_path,
        {
            # file name and directory mean nothing: the type is found by what the file declares
            "src/Misc/Odd.cs": "namespace Acme.Util\n{\n    public class Helper { public enum Kind { A } }\n}\n",
            "src/Scoped.cs": "namespace Acme.Scoped;\n\npublic struct Pair { }\n",
            # declarations wrapped in #if / #region are still declarations
            "src/Wrapped.cs": "#if NET\n#region r\nnamespace Acme.Wrapped\n{\n    public interface IThing { }\n}\n#endregion\n#endif\n",
            "src/Partial1.cs": "namespace Acme.Util { public partial class Split { } }\n",
            "src/Partial2.cs": "namespace Acme.Util { public partial class Split { } }\n",
            "src/SharedPartial.cs": "#if RUNNER\nnamespace Acme.Runner;\n#else\nnamespace Acme.Core;\n#endif\npublic partial class Msg { }\n",
            "src/SplitHeader.cs": "namespace Acme.Tests\n{\n    public class XAssert { }\n    public class Base\n    {\n#if A\n        protected Base()\n#else\n        protected void Setup()\n#endif\n        { }\n    }\n}\n",
        },
    )
    src = (
        b"using System;\n"
        b"using Acme.Util;\n"  # a namespace: contract C7, no edge
        b"using static Acme.Util.Helper;\n"
        b"using static Acme.Util.Helper.Kind;\n"  # a nested type falls back to its owner
        b"using Pair = Acme.Scoped.Pair;\n"
        b"using Ns = Acme.Wrapped;\n"  # an alias of a namespace is a namespace
        b"global using static Acme.Util.Split;\n"
        b"using M = Acme.Runner.Msg;\n"
        b"using Assert = Acme.Tests.XAssert;\n"
        b"using static Missing.Thing;\n"
        b"namespace Acme.Util { using Scoped; using static Helper; class C { void M() { using (var x = new D()) { } } } }\n"
    )
    assert iga.csharp_imports(src, "src/Use.cs", g) == [
        set(),  # System
        set(),
        {"src/Misc/Odd.cs"},
        {"src/Misc/Odd.cs"},
        {"src/Scoped.cs"},
        set(),
        {"src/Partial1.cs", "src/Partial2.cs"},  # a partial type is several files
        {"src/SharedPartial.cs"},
        {"src/SplitHeader.cs"},
        set(),
        set(),  # relative `using Scoped;` under Acme.Util is no namespace of the repo
        {"src/Misc/Odd.cs"},  # `using static Helper;` under the enclosing Acme.Util
    ]


def _star(hub, leaves):
    return {(leaf, hub) for leaf in leaves}


def test_hub_agreement_identical_graphs_agree_fully():
    nodes = [f"f{i}.py" for i in range(14)]
    edges = _star("f0.py", nodes[1:]) | _star("f1.py", nodes[3:])
    h = iga.hub_agreement(edges, set(edges), nodes)
    assert (h["overlap_at_k"], h["spearman"], h["k"], h["n"]) == (1.0, 1.0, 10, 14)


def test_hub_agreement_drops_when_the_engine_misses_the_hub():
    nodes = [f"f{i:02}.py" for i in range(30)]
    truth = {(f"f{i:02}.py", f"f{i - 20:02}.py") for i in range(20, 30)}  # f00-f09 are the hubs
    engine = {(f"f{i:02}.py", f"f{i - 10:02}.py") for i in range(20, 30)}  # f10-f19 instead
    h = iga.hub_agreement(engine, truth, nodes)
    assert h["overlap_at_k"] < 1.0
    assert h["spearman"] is not None and h["spearman"] < 1.0


def test_hub_agreement_is_none_for_thin_input():
    nodes = [f"f{i}.py" for i in range(9)]
    edges = _star("f0.py", nodes[1:])
    assert iga.hub_agreement(edges, edges, nodes) is None  # fewer than k files
    more = [f"f{i}.py" for i in range(12)]
    assert iga.hub_agreement(edges, set(), more) is None  # no truth edges


def test_hub_agreement_ignores_edges_outside_the_node_set_and_edge_order():
    nodes = [f"f{i}.py" for i in range(12)]
    truth = _star("f0.py", nodes[1:])
    a = iga.hub_agreement(truth | {("f1.py", "other.c")}, truth, nodes)
    b = iga.hub_agreement(set(reversed(sorted(truth))), truth, nodes)
    assert a == b == iga.hub_agreement(truth, truth, nodes)


def test_hub_spearman_ranks_within_the_compared_set():
    # nine hubs in the same order, one false hub the truth ranks last: Pearson on whole-graph ranks reads
    # this as near zero (Elixir's 0.02), Spearman does not
    engine_ranks = [1.0, 2.0, 3.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 4.0]
    truth_ranks = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 48.5]
    assert round(iga._spearman(engine_ranks, truth_ranks), 4) == round(1 - 6 * (7 * 1 + 7**2) / (11 * 120), 4)
    assert iga._average_ranks([5.0, 1.0, 5.0]) == [2.5, 1.0, 2.5]
    assert iga._spearman([1.0, 1.0], [1.0, 2.0]) is None


def _ada_variants(tmp_path, importer_dir):
    """12 units each imported by the later ones, plus `dev`, declared once per chip and imported by all."""
    files = {f"chips/{chip}/dev.ads": "package Dev is\nend Dev;\n" for chip in ("c1", "c2", "c3")}
    for i in range(12):
        withs = "".join(f"with U{j:02};\n" for j in range(i))
        files[f"{importer_dir}/u{i:02}.ads"] = f"with Dev;\n{withs}package U{i:02} is\nend U{i:02};\n"
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
    units = {(f"{importer_dir}/u{i:02}.ads", f"{importer_dir}/u{j:02}.ads") for i in range(12) for j in range(i)}
    return {rel: "ada" for rel in files}, units


def test_hub_truth_follows_the_file_the_engine_linked_when_a_set_has_several(tmp_path):
    langs, units = _ada_variants(tmp_path, "src")
    engine = units | {(s, "chips/c2/dev.ads") for s in langs if s.startswith("src/")}
    r = iga.score_group(tmp_path, langs, engine, ("ada",))["ada"]
    assert (r["correct"], r["found"]) == (r["edges"], r["imports"])
    assert (r["hubs"]["overlap_at_k"], r["hubs"]["spearman"]) == (1.0, 1.0)


def test_hub_truth_leaves_out_an_import_the_source_cannot_settle(tmp_path):
    langs, units = _ada_variants(tmp_path, "src")
    r = iga.score_group(tmp_path, langs, units, ("ada",))["ada"]
    assert {c for c, _, _ in r["causes"]} == {iga.UNDECIDED_CAUSE} and r["found"] < r["imports"]
    assert (r["hubs"]["overlap_at_k"], r["hubs"]["spearman"]) == (1.0, 1.0)


def test_hub_truth_keeps_a_missed_import_the_source_does_settle(tmp_path):
    langs, units = _ada_variants(tmp_path, "chips/c1")  # the importers' own directory picks c1's dev
    r = iga.score_group(tmp_path, langs, units, ("ada",))["ada"]
    assert iga.UNDECIDED_CAUSE not in {c for c, _, _ in r["causes"]}
    assert r["hubs"]["overlap_at_k"] < 1.0


def test_hub_drift_names_a_figure_the_baseline_no_longer_matches():
    base = {"groovy": {"hub_overlap_at_10": 0.6, "hub_spearman": 0.1}, "c": {"hub_overlap_at_10": 1.0}, "r": {}}
    now = {"groovy": {"hub_overlap_at_10": 0.9, "hub_spearman": 0.1}, "c": {"hub_overlap_at_10": 1.0}}
    assert iga.hub_drift(now, base) == ["groovy: hub_overlap_at_10 0.6 -> 0.9"]


def test_score_group_records_hubs(tmp_path):
    files = {f"pkg/m{i}.py": "" for i in range(12)}
    files["pkg/__init__.py"] = ""
    files["pkg/user.py"] = "from pkg import m1, m2\n"
    (tmp_path / "pkg").mkdir(exist_ok=True)
    for rel, text in files.items():
        (tmp_path / rel).write_text(text)
    langs = {rel: "python" for rel in files}
    r = iga.score_group(tmp_path, langs, {("pkg/user.py", "pkg/m1.py")}, ("python",))["python"]
    assert r["hubs"]["n"] == 14 and r["hubs"]["k"] == 10
    assert 0.0 <= r["hubs"]["overlap_at_k"] <= 1.0


def _go_repo(tmp_path):
    """12 two-file packages; package i is imported by every later package's a.go."""
    files = {"go.mod": "module ex.com/m\n"}
    for i in range(12):
        imports = "".join(f'import "ex.com/m/p{j:02}"\n' for j in range(i))
        files[f"p{i:02}/a.go"] = f"package p{i:02}\n{imports}"
        files[f"p{i:02}/b.go"] = f"package p{i:02}\n"
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
    return {rel: "go" for rel in files if rel.endswith(".go")}


def test_go_hubs_are_ranked_over_packages_not_the_representative_file(tmp_path):
    langs = _go_repo(tmp_path)
    engine = {(f"p{i:02}/a.go", f"p{j:02}/b.go") for i in range(12) for j in range(i)}  # one file per package
    r = iga.score_group(tmp_path, langs, engine, ("go",))["go"]
    assert (r["correct"], r["found"]) == (r["edges"], r["imports"])
    assert r["hubs"] == {"overlap_at_k": 1.0, "spearman": 1.0, "k": 10, "n": 12}
    # the per-file graph reads the same correct edges as a disagreement
    truth = {(s, d.replace("b.go", x)) for s, d in engine for x in ("a.go", "b.go")}
    assert iga.hub_agreement(engine, truth, langs)["spearman"] < 0.9


def test_go_hubs_still_drop_when_the_engine_links_the_wrong_package(tmp_path):
    langs = _go_repo(tmp_path)
    wrong = {(f"p{i:02}/a.go", f"p{11 - j:02}/b.go") for i in range(12) for j in range(i) if 11 - j != i}
    assert iga.score_group(tmp_path, langs, wrong, ("go",))["go"]["hubs"]["spearman"] < 0.5


def test_ocaml_hubs_join_an_interface_to_its_implementation():
    nodes = [f"src/m{i:02}{ext}" for i in range(12) for ext in (".ml", ".mli")]
    engine = {(f"src/m{i:02}.ml", f"src/m{j:02}.ml") for i in range(12) for j in range(i)}
    truth = engine | {(s, d + "i") for s, d in engine}
    h = iga.hub_agreement(engine, truth, nodes, lang="ocaml")
    assert h == {"overlap_at_k": 1.0, "spearman": 1.0, "k": 10, "n": 12}
    assert iga._hub_means([h], "ocaml")["hub_unit"] == "modules"
    assert "hub_unit" not in iga._hub_means([h], "python")


def test_regressions_ignore_hub_fields_and_old_baselines_still_load():
    base = {"python": {"imports": 100, "engine_edges": 90, "precision_pct": 90.0, "recall_pct": 60.0}}
    cur = {"python": {"precision_pct": 90.0, "recall_pct": 60.0, "hub_overlap_at_10": 0.0, "hub_spearman": -1.0}}
    assert iga.regressions(cur, base) == []
    assert "n/a" in iga.render({"python": {**base["python"], "repos": "r", "files": 1, "fp": 0, "fn": 0}})


@needs_ts
def test_swift_resolves_by_target_and_declared_type_never_by_path(tmp_path):
    g = _group(
        tmp_path,
        {
            "Package.swift": (
                "import PackageDescription\n"
                'let package = Package(name: "P", targets: [\n'
                '  .target(name: "Core", dependencies: ["Odd"]),\n'
                '  .target(name: "Odd", path: "Vendor/odd"),\n'
                '  .testTarget(name: "CoreTests", dependencies: ["Core"]),\n'
                "])\n"
            ),
            # file name and directory mean nothing: the name is found by what the file declares
            "Sources/Core/Misc.swift": (
                "public struct Pair { public enum Kind { case a } }\n"
                "public protocol Proto {}\n"
                "public typealias Alias = Int\n"
                "public func helper() {}\n"
                "public let limit = 1\n"
                "public var counter = 0\n"
                "#if os(Linux)\npublic final class Wrapped {}\n#endif\n"
            ),
            "Sources/Core/Split1.swift": "public struct Split {}\n",
            "Sources/Core/Split2.swift": "extension Split {}\n",
            "Vendor/odd/Thing.swift": "public class Thing {}\n",
            "Tests/CoreTests/Pair.swift": "struct Pair {}\n",
        },
    )
    src = (
        b"import Foundation\n"
        b"import Core\n"  # a module: contract C7, no edge
        b"@testable import Core\n"
        b"@_exported import Odd\n"
        b"public import Core\n"
        b"import struct Core.Pair\n"
        b"import struct Core.Pair.Kind\n"  # a nested type falls back to its owner
        b"import protocol Core.Proto\n"
        b"import typealias Core.Alias\n"
        b"import func Core.helper\n"
        b"import let Core.limit\n"
        b"import var Core.counter\n"
        b"import class Core.Wrapped\n"
        b"import struct Core.Split\n"  # a type and its extension are two files
        b"import class Odd.Thing\n"  # a custom `path:` is honoured
        b"import struct WinSDK.CONSOLE_SCREEN_BUFFER_INFO\n"  # no target of the repo
        b"import struct Core.Missing\n"
    )
    assert iga.swift_imports(src, "Sources/App/Use.swift", g) == [
        set(),
        set(),
        set(),
        set(),
        set(),
        {"Sources/Core/Misc.swift"},
        {"Sources/Core/Misc.swift"},
        {"Sources/Core/Misc.swift"},
        {"Sources/Core/Misc.swift"},
        {"Sources/Core/Misc.swift"},
        {"Sources/Core/Misc.swift"},
        {"Sources/Core/Misc.swift"},
        {"Sources/Core/Misc.swift"},
        {"Sources/Core/Split1.swift", "Sources/Core/Split2.swift"},
        {"Vendor/odd/Thing.swift"},
        set(),
        set(),
    ]


@needs_ts
def test_powershell_import_module_dot_source_and_using_module(tmp_path):
    g = _group(
        tmp_path,
        {
            "a/m.psm1": "",
            "a/x.ps1": "",
            "bin/P.psd1": "",
            "lib/h.ps1": "",
        },
    )
    src = (
        b"Import-Module $PSScriptRoot\\..\\bin\\P.psd1 -DisableNameChecking\n"
        b"Import-Module -Name 'm.psm1'\n"
        b"Import-Module P\n"
        b'$r = . "$PSScriptRoot/x.ps1"\n'
        b". $f\n"
        b"using module m\n"
        b"using namespace System.IO\n"
        b"# . lib/h.ps1\n"
        b'$s = "Import-Module lib/h.ps1"\n'
        b"Import-Module -Force $root\\lib\\h.ps1\n"
        b"Import-Module Other\n"
    )
    assert iga.powershell_imports(src, "a/z.ps1", g) == [
        {"bin/P.psd1"},
        {"a/m.psm1"},
        {"bin/P.psd1"},
        {"a/x.ps1"},
        {"a/m.psm1"},
        {"lib/h.ps1"},
        set(),
    ]


@needs_ts
def test_tcl_requires_the_grammar_loses_are_still_read(tmp_path):
    g = _group(
        tmp_path,
        {
            "a.tcl": "package provide a 1\n",
            "b.tcl": "package provide b 1\n",
            "c.tcl": "$ip eval {package provide c::plugin 1}\n",
            "d.tcl": "# package provide d 1\nputs {package provide d 1}\n",
        },
    )
    comments = b"package require a;   # one\npackage require b;   # two\npackage require c::plugin ; # three\n"
    assert sorted(map(sorted, iga.tcl_imports(comments, "m.tcl", g))) == [["a.tcl"], ["b.tcl"], ["c.tcl"]]
    nested = (
        b"switch $x {\n  one {\n    if {![catch {package require a}]\n        || $y} {}\n  }\n}\n"
        b"if { 0 } {\n    package require b\n}\n"
    )
    assert sorted(map(sorted, iga.tcl_imports(nested, "m.tcl", g))) == [["a.tcl"], ["b.tcl"]]
    not_code = b'# package require a\nset x 1 ;# package require a\nputs "package require a"\n'
    assert iga.tcl_imports(not_code, "m.tcl", g) == []
    assert iga.tcl_imports(b"package require d\n", "m.tcl", g) == [set()]


@needs_ts
def test_tcl_source_joined_onto_the_script_directory_is_read(tmp_path):
    """tcllib `modules/dns/ip.tcl:549`: the bracketed base directory is one word of the join (#10716)."""
    g = _group(tmp_path, {"dns/ip.tcl": "", "dns/ipMore.tcl": "", "dns/sub/x.tcl": "", "math/ipMore.tcl": ""})

    def read(line: bytes) -> list[list[str]]:
        return [sorted(files) for files in iga.tcl_imports(line, "dns/ip.tcl", g)]

    assert read(b"source [file join [file dirname [info script]] ipMore.tcl]\n") == [["dns/ipMore.tcl"]]
    assert read(b"source [file join [file dirname [file normalize [info script]]] sub x.tcl]\n") == [["dns/sub/x.tcl"]]
    assert read(b"source [file join [file dirname [info script]] $name]\n") == []


@needs_ts
def test_tcl_source_literal_tail_and_package_provide(tmp_path):
    g = _group(
        tmp_path,
        {
            "m/main.tcl": "",
            "m/foo.tcl": "package provide foo::bar 1.0\n",
            "m/q.tcl": "",
            "m/a.tcl": "",
            "m/x/y.tcl": "",
            "tm/baz-1.2.tm": "",
        },
    )
    src = (
        b"source [file join $d x y.tcl]\n"
        b"source $d/a.tcl\n"
        b'source "q.tcl"\n'
        b"package require -exact foo::bar 1.0\n"
        b"package require baz\n"
        b"package require Tcl 8.6\n"
        b"source [lindex $a 0]\n"
        b"# source a.tcl\n"
        b'puts "source a.tcl"\n'
    )
    assert iga.tcl_imports(src, "m/main.tcl", g) == [
        {"m/x/y.tcl"},
        {"m/a.tcl"},
        {"m/q.tcl"},
        {"m/foo.tcl"},
        {"tm/baz-1.2.tm"},
        set(),
        set(),
    ]


def test_groovy_script_loads_resolve_by_path_from_the_loaders_directory(tmp_path):
    g = _group(
        tmp_path,
        {"p/run.groovy": "", "p/u/a.groovy": "", "p/b.groovy": "", "c.groovy": "", "p/d.groovy": ""},
    )
    src = (
        b'def a = loadScript(new File("${scriptDir}/u/a.groovy"))\n'
        b"File f = new File(scriptDir, 'b.groovy')\n"
        b'runScript new File("$scriptDir/../c.groovy")\n'
        b'evaluate(new File("d.groovy"))\n'
        b'// loadScript(new File("b.groovy"))\n'
        b'/* loadScript(new File("b.groovy")) */\n'
        b'loadScript(new File("${props.dir}/b.groovy"))\n'
        b'loadScript(new File(otherDir, "b.groovy"))\n'
        b'def x = new File("b.groovy")\n'
    )
    assert iga.groovy_imports(src, "p/run.groovy", g) == [
        {"p/u/a.groovy"},
        {"p/b.groovy"},
        {"c.groovy"},
        {"p/d.groovy"},
    ]


def test_groovy_variable_gradle_and_jenkins_loads_resolve_by_path(tmp_path):
    g = _group(tmp_path, {"p/build.gradle": "", "p/a.groovy": "", "p/g/b.gradle": "", "c.gradle": "", "p/d.groovy": ""})
    src = (
        b'def f = new File("a.groovy")\n'
        b'def unused = new File("d.groovy")\n'
        b"loadScript(f)\n"
        b"apply from: 'g/b.gradle'\n"
        b'apply(from: file("$projectDir/../c.gradle"))\n'
        b'apply from: "$rootDir/c.gradle"\n'
        b"// apply from: 'g/b.gradle'\n"
        b"def steps = load 'd.groovy'\n"
        b"props.load('a.groovy')\n"
    )
    assert iga.groovy_imports(src, "p/build.gradle", g) == [
        {"p/a.groovy"},
        {"p/g/b.gradle"},
        {"c.gradle"},
        {"p/d.groovy"},
    ]


def test_groovy_resolves_by_package_and_declared_type_never_by_path(tmp_path):
    g = _group(
        tmp_path,
        {
            # file name and directory mean nothing: the name is found by what the file declares
            "src/main/groovy/Misc.groovy": (
                "package a.b\n\n"
                "class Pair { static class Inner {} static int helper() { 1 } }\n"
                "interface Proto {}\n"
                "trait Walks {}\n"
                "enum Kind { A }\n"
                "@interface Marker {}\n"
            ),
            "x/Split1.groovy": "package a.b\nclass Split {}\n",
            "x/Split2.groovy": "package a.b\nclass Split {}\n",
            "scripts/build.gradle": "def x = 1\n",
            "scripts/Tool.groovy": "println 'hi'\n",
            "lib/c/Other.groovy": "package c\nclass Other {}\n",
            "lib/a/b/Native.java": "package a.b;\npublic class Native {}\n",
        },
    )
    src = (
        b"package app\n"
        b"import a.b.Pair\n"
        b"import a.b.Pair as P\n"
        b"import a.b.Pair.Inner\n"  # a nested name falls back to its owner
        b"import static a.b.Pair.helper\n"
        b"import static a.b.Pair.*\n"  # an owner's members: its file
        b"import a.b.*\n"  # a package: contract C7, no edge
        b"import a.b.Proto\n"
        b"import a.b.Walks\n"
        b"import a.b.Kind\n"
        b"import a.b.Marker\n"
        b"import a.b.Split\n"  # declared in two files
        b"import Tool\n"  # a script declares its file stem
        b"import c.Other\n"
        b"import a.b.Native\n"  # a Java class, by Java's path rule
        b"import java.util.List\n"
        b"import groovy.json.JsonSlurper\n"
        b"import a.b.Missing\n"
        b"// import c.Other\n"
        b"/* import c.Other */\n"
        b"def s = '''\nimport c.Other\n'''\n"
    )
    misc = {"src/main/groovy/Misc.groovy"}
    assert iga.groovy_imports(src, "app/Use.groovy", g) == [
        misc,
        misc,
        misc,
        misc,
        misc,
        set(),
        misc,
        misc,
        misc,
        misc,
        {"x/Split1.groovy", "x/Split2.groovy"},
        {"scripts/Tool.groovy"},
        {"lib/c/Other.groovy"},
        {"lib/a/b/Native.java"},
        set(),
        set(),
        set(),
    ]


def test_fortran_resolves_by_module_name_never_by_path(tmp_path):
    g = _group(
        tmp_path,
        {
            # the file name means nothing: the module is found by what the file declares
            "src/a_file.f90": "module Alpha_Mod\ncontains\n  module subroutine s()\n  end subroutine\nend module Alpha_Mod\n",
            "src/beta.F90": "! module ghost\nmodule beta\nend module beta\n",
            "src/dup1.f90": "module twin\nend module\n",
            "lib/dup2.f90": "module twin\nend module\n",
            "old/fixed.f": "c module cmt\n      module fixedmod\n      end module\n",
            "src/sub.f90": "submodule (alpha_mod) child\nend submodule\n",
            "src/iso_fortran_env.f90": "module iso_fortran_env\nend module\n",
            "inc/consts.inc": "integer :: k\n",
            "src/notes.txt": "module notmine\n",
        },
    )
    src = (
        b"program p\n"
        b"  use alpha_mod\n"  # case-insensitive
        b"  use :: beta\n"
        b"  USE beta, only: x\n"
        b"  use, non_intrinsic :: beta\n"
        b"  use, intrinsic :: iso_fortran_env\n"  # the standard's module: no edge
        b"  use twin\n"  # declared in two files
        b"  use fixedmod\n"
        b"  use ghost\n"  # only in a comment
        b"  use child\n"  # a submodule is not usable
        b"  use notmine\n"  # not a Fortran file
        b"  use missing_mod\n"
        b"  ! use beta\n"
        b"  use_count = 3\n"  # not a use statement
        b"  module_x = 1\n"
        b"  include 'consts.inc'\n"
        b"  include 'absent.inc'\n"
        b"end program\n"
    )
    assert iga.fortran_imports(src, "inc/main.f90", g) == [
        {"src/a_file.f90"},
        {"src/beta.F90"},
        {"src/beta.F90"},
        {"src/beta.F90"},
        set(),
        {"src/dup1.f90", "lib/dup2.f90"},
        {"old/fixed.f"},
        set(),
        set(),
        set(),
        set(),
        {"inc/consts.inc"},
        set(),
    ]


def test_fortran_submodule_depends_on_its_module_and_parent_submodule(tmp_path):
    g = _group(
        tmp_path,
        {
            "p.f90": "module parent\nend module\n",
            "c.f90": "submodule(parent) child1\nend submodule\n",
            "other.f90": "submodule(elsewhere) child1\nend submodule\n",
        },
    )
    assert iga.fortran_imports(b"submodule (Parent) c2\n", "c2.f90", g) == [{"p.f90"}]
    assert iga.fortran_imports(b"submodule(parent:child1) gc\n", "gc.f90", g) == [{"p.f90"}, {"c.f90"}]
    assert iga.fortran_imports(b"use child1\n", "x.f90", g) == [set()]


def test_fortran_fixed_form_comment_column_one_is_not_a_statement(tmp_path):
    g = _group(tmp_path, {"a.f90": "module a\nend module\n"})
    src = b"c      use a\n*      use a\n      use a\n"
    assert iga.fortran_imports(src, "old/x.f", g) == [{"a.f90"}]


def test_objc_framework_include_finds_the_header_in_a_framework_the_repo_builds(tmp_path):
    g = _group(
        tmp_path,
        {
            "Kit.podspec": "Pod::Spec.new do |s|\n  s.header_dir = 'KitHeaders'\nend\n",
            "Source/A.h": "",
            "Source/Sub/B+Private.h": "",
            "Source/C.mm": "",
            "Other/Kit/D.h": "",
            "Elsewhere.xcodeproj/project.pbxproj": "",
            "Source/E.h": "",
        },
    )
    src = (
        b"#import <Kit/A.h>\n"  # the framework is `Kit.podspec`
        b"#import <KitHeaders/B+Private.h>\n"  # header_dir, a flattened path tail
        b"#include <Kit/C.h>\n"  # absent header
        b"#import <Kit/D.h>\n"  # a real path wins: Other/Kit/D.h
        b"#import <Elsewhere/E.h>\n"  # `Elsewhere.xcodeproj`
        b"#import <Foundation/Foundation.h>\n"  # not this repo's framework
        b"#import <vector>\n"
        b'#import "A.h"\n'
        b"@import UIKit;\n"
    )
    expect = [
        {"Source/A.h"},
        {"Source/Sub/B+Private.h"},
        set(),
        {"Other/Kit/D.h"},
        {"Source/E.h"},
        set(),
        set(),
        {"Source/A.h"},  # `"A.h"` quoted: not beside the file, so by suffix
    ]
    for rel in ("inc/main.m", "inc/main.mm", "inc/main.h"):
        assert iga.EXTRACTORS["objective-c"](src, rel, g) == expect


def test_c_angle_include_searches_only_the_include_path(tmp_path):
    """#8161: libuv's `<errno.h>` is libc's, not include/uv/errno.h -- libuv's `-Iinclude` reaches that file only as
    `uv/errno.h`. An angle include resolves through an include root: the repo root, include/ or inc/, or a directory a
    multi-segment include of the repo resolves through (test/gtest/, from `"gtest/gtest.h"`)."""
    g = _group(
        tmp_path,
        {
            "include/uv.h": '#include "uv/errno.h"\n',
            "include/uv/errno.h": "",
            "src/core.c": "",
            "adapters/poll.h": "",
            "hiredis.h": "",
            "test/gtest/gtest/gtest.h": "",
            "test/gtest/gtest/gtest-spi.h": "",
            "test/a.cc": '#include "gtest/gtest.h"\n',
        },
    )
    src = (
        b"#include <errno.h>\n"  # libc: include/uv/ is not on the include path
        b"#include <uv/errno.h>\n"  # through include/
        b"#include <uv.h>\n"
        b"#include <poll.h>\n"  # adapters/ is not on it either
        b"#include <hiredis.h>\n"  # the repo root is
        b"#include <gtest/gtest-spi.h>\n"  # test/gtest/ is, by test/a.cc's include
        b'#include "errno.h"\n'  # quoted: beside the file, else any directory (build config we do not read)
    )
    assert iga.c_imports("c")(src, "src/core.c", g) == [
        set(),
        {"include/uv/errno.h"},
        {"include/uv.h"},
        set(),
        {"hiredis.h"},
        {"test/gtest/gtest/gtest-spi.h"},
        {"include/uv/errno.h"},
    ]
    assert g.include_roots() == {"", "include", "test/gtest"}


def test_c_does_not_use_the_objc_framework_rule(tmp_path):
    g = _group(tmp_path, {"Kit.podspec": "", "Source/A.h": ""})
    assert iga.EXTRACTORS["c"](b"#include <Kit/A.h>\n", "x.c", g) == [set()]


def test_matlab_resolves_by_package_and_name_never_by_path(tmp_path):
    g = _group(
        tmp_path,
        {
            "+pkg/+sub/Widget.m": "classdef Widget\nend\n",
            "+pkg/helper.m": "function helper()\nend\n",
            "@Old/Old.m": "classdef Old\nend\n",
            "@Old/method.m": "function method(o)\nend\n",
            "ETS.m": "classdef ETS\nend\n",
            "+pkg/private/hidden.m": "function hidden()\nend\n",
        },
    )
    src = (
        b"import pkg.sub.Widget\n"
        b"  import pkg.helper;\n"
        b"import pkg.sub.*\n"  # a package: no file, no edge
        b"import ETS.*\n"  # a class: its static members
        b"import ETS.make\n"  # a member: the owner's file
        b"import Old.*\n"
        b"import pkg.Widget pkg.helper\n"  # two arguments on one line
        b"import matlab.unittest.TestCase\n"  # external
        b"import pkg.sub.Missing\n"
        b"% import pkg.helper\n"
        b"%{\nimport ETS.*\n%}\n"
        b"important = 1\n"
        b"import = 2\n"
    )
    assert iga.matlab_imports(src, "t/test.m", g) == [
        {"+pkg/+sub/Widget.m"},
        {"+pkg/helper.m"},
        set(),
        {"ETS.m"},
        {"ETS.m"},
        {"@Old/Old.m"},
        set(),
        {"+pkg/helper.m"},
        set(),
        set(),
    ]


def test_elixir_resolves_by_module_name_never_by_path(tmp_path):
    g = _group(
        tmp_path,
        {
            "lib/a/conn.ex": "defmodule App.Conn do\n  defmodule Inner do\n  end\nend\n",
            "lib/b/router.ex": "defmodule App.Router do\nend\n",
            "lib/c/util.exs": "defmodule App.Util do\nend\n",
            "lib/d/doc.ex": 'defmodule App.Doc do\n  @moduledoc """\n  alias App.Router\n  """\nend\n',
        },
    )
    src = (
        b"defmodule App.Main do\n"
        b"  alias App.Conn\n"
        b"  alias App.Router, as: R\n"
        b"  import App.Util, only: [x: 1]\n"
        b"  require App.Conn.Inner\n"
        b"  use App.Doc\n"
        b"  alias App.{Conn,\n    Router}\n"
        b"  alias __MODULE__.Missing\n"
        b"  alias Elixir.App.Conn\n"
        b"  alias Plug.Conn\n"  # external
        b"  alias App\n"  # a namespace prefix: no file
        b"  # alias App.Router\n"
        b'  @doc """\n  alias App.Util\n  """\n'
        b"  alias App.Main\n"  # own module: no edge
        b"  import :erlang\n"
        b"end\n"
    )
    assert iga.elixir_imports(src, "lib/main.ex", g) == [
        {"lib/a/conn.ex"},
        {"lib/b/router.ex"},
        {"lib/c/util.exs"},
        {"lib/a/conn.ex"},
        {"lib/d/doc.ex"},
        {"lib/a/conn.ex"},
        {"lib/b/router.ex"},
        set(),
        {"lib/a/conn.ex"},
        set(),
        set(),
        set(),
    ]


def test_erlang_resolves_by_module_and_include_never_by_guess(tmp_path):
    g = _group(
        tmp_path,
        {
            "src/app_sup.erl": "-module(app_sup).\n",
            "src/app_handler.erl": "-module(app_handler).\n",
            "src/sub/app_util.erl": "-module(app_util).\n",
            "src/app.hrl": "",
            "include/app_defs.hrl": "",
            "src/sub/local.hrl": "",
            "test/t_SUITE.erl": "-module(t_SUITE).\n",
            "apps/core/include/core.hrl": "",
        },
    )
    src = (
        b"-module(app_main).\n"
        b'-include("app.hrl").\n'  # beside this file
        b'-include("app_defs.hrl").\n'  # ../include/
        b'-include("sub/local.hrl").\n'  # relative path
        b'-include_lib("core/include/core.hrl").\n'  # app dir in the repo
        b'-include_lib("kernel/include/file.hrl").\n'  # OTP: external
        b'-include("missing.hrl").\n'
        b"-behaviour(app_handler).\n"
        b"-behavior(app_sup).\n"
        b"-behaviour(gen_server).\n"  # OTP
        b"-import(app_util, [f/1, g/2]).\n"
        b"-import(lists, [map/2]).\n"
        b"-behaviour(app_main).\n"  # own module: no edge
        b'% -include("app.hrl").\n'
        b'X = "-behaviour(app_sup).",\n'
        b"-spec f() -> ok.\n"
    )
    assert iga.erlang_imports(src, "src/app_main.erl", g) == [
        {"src/app.hrl"},
        {"include/app_defs.hrl"},
        {"src/sub/local.hrl"},
        {"apps/core/include/core.hrl"},
        set(),
        set(),
        {"src/app_handler.erl"},
        {"src/app_sup.erl"},
        set(),
        {"src/sub/app_util.erl"},
        set(),
        set(),
    ]
    # an .hrl is found from a test directory by the same rule, and a file's own include is no edge
    assert iga.erlang_imports(b'-include("../include/app_defs.hrl").\n', "test/t_SUITE.erl", g) == [
        {"include/app_defs.hrl"}
    ]
    assert iga.erlang_imports(b'-include("app.hrl").\n', "src/app.hrl", g) == [set()]


def test_ocaml_resolves_by_module_name_never_by_path(tmp_path):
    g = _group(
        tmp_path,
        {
            "src/lib_util.ml": "",
            "src/lib_util.mli": "",
            "src/lib_core.ml": "",
            "src/sub/lib_extra.ml": "",
            "src/lib.ml": "",
            "src/lib_main.ml": "",
        },
    )
    src = (
        b"open Lib_util\n"
        b"open! Lib_core\n"
        b"  include Lib_extra\n"
        b"open Lib.Term.Syntax\n"  # first component with a file
        b"open Stdlib.Printf\n"  # external
        b"open Missing\n"
        b"let f () = let open Lib_core in x\n"
        b"open Lib_main\n"  # own module: no edge
        b"(* open Lib_core (* nested open Lib_util *) open Lib_util *)\n"
        b'let s = "open Lib_core"\n'
        b"let c = '\"'\n"
        b"open Lib_util\n"  # a char literal does not start a string
        b"module X = Lib_core\n"  # an alias is not an import statement
        b"let y = Lib_core.z\n"
    )
    assert iga.ocaml_imports(src, "src/lib_main.ml", g) == [
        {"src/lib_util.ml", "src/lib_util.mli"},
        {"src/lib_core.ml"},
        {"src/sub/lib_extra.ml"},
        {"src/lib.ml"},
        set(),
        set(),
        {"src/lib_core.ml"},
        set(),
        {"src/lib_util.ml", "src/lib_util.mli"},
    ]
    # an .mli sees its own .ml's module as itself
    assert iga.ocaml_imports(b"open Lib_util\n", "src/lib_util.mli", g) == [set()]
    assert iga.ocaml_imports(b"", "src/lib_util.ml", g) == []


def test_julia_resolves_by_module_name_never_by_path(tmp_path):
    g = _group(
        tmp_path,
        {
            "src/Pkg.jl": "module Pkg\nend\n",
            "src/graphs/Local.jl": "module Local\nmodule Inner\nend\nend\n",
            "src/other/Sub.jl": "baremodule Sub\nend\n",
            "src/Test/Test.jl": "module Test\nend\n",
            "src/main.jl": "",
        },
    )
    src = (
        b"using .Local\n"
        b"import ..Pkg: a, b\n"  # after `:` only the first path
        b"using Pkg.Local.Inner\n"  # absolute: entry, then deepest declared submodule
        b"using .Sub, .Local\n"  # each path of a list
        b"using Pkg\n"  # package entry file
        b"using Test\n"  # stdlib, not the repo's own `module Test`
        b"using Statistics: mean\n"  # external
        b"using .Missing\n"
        b"import .Sub as S\n"
        b"using Pkg # using .Local\n"
        b"#= using .Local\nusing .Sub =#\n"
        b'x = "using .Local"\n'
        b'doc = """\nusing .Sub\n"""\n'
        b"c = '\"'\n"
        b"using .Sub\n"  # a char literal does not start a string
        b'include("other/Sub.jl")\n'  # a file import (#10703): resolved by path, listed first
    )
    assert iga.julia_imports(src, "src/main.jl", g) == [
        {"src/other/Sub.jl"},
        {"src/graphs/Local.jl"},
        {"src/Pkg.jl"},
        {"src/graphs/Local.jl"},
        {"src/other/Sub.jl"},
        {"src/graphs/Local.jl"},
        {"src/Pkg.jl"},
        set(),
        set(),
        set(),
        {"src/other/Sub.jl"},
        {"src/Pkg.jl"},
        {"src/other/Sub.jl"},
    ]
    # a file's reference to its own module is no edge; an empty file has no statements
    assert iga.julia_imports(b"using .Local\n", "src/graphs/Local.jl", g) == [set()]
    assert iga.julia_imports(b"", "src/main.jl", g) == []


def test_nim_resolves_by_path_and_reads_every_import_form(tmp_path):
    g = _group(
        tmp_path,
        {
            "lib/pkg.nim": "",
            "lib/pkg/a.nim": "",
            "lib/pkg/b.nim": "",
            "lib/pkg/sub/c.nim": "",
            "lib/util.nim": "",
            "lib/pkg/loc.nim": "",
            "lib/main.nim": "",
        },
    )
    src = (
        b"import pkg/a\n"
        b"import pkg/[a, b, sub/c]\n"  # a bracket group scores each leaf
        b"import ./util, std/os\n"  # a list; std is the stdlib
        b"from pkg/b import x, y\n"  # only the module
        b"include util\n"
        b"import\n  pkg/a,\n  pkg/b\n"  # continues after a bare import and a trailing comma
        b"import pkg/a as pa\n"
        b"import pkg/b except foo, bar\n"
        b"import missing\n"
        b"export pkg/a\n"  # not an import
        b"#[ import util\n  #[ nested ]# import pkg/a ]#\n"
        b"##[ import pkg/b ]##\n"
        b"# import util\n"
        b'x = "import util"\n'
        b'y = """\nimport pkg/a\n"""\n'
        b"z = a[0]#import util\n"
        b"  import pkg/loc\n"  # indented (inside a `when`)
    )
    assert iga.nim_imports(src, "lib/main.nim", g) == [
        {"lib/pkg/a.nim"},
        {"lib/pkg/a.nim"},
        {"lib/pkg/b.nim"},
        {"lib/pkg/sub/c.nim"},
        {"lib/util.nim"},
        set(),
        {"lib/pkg/b.nim"},
        {"lib/util.nim"},
        {"lib/pkg/a.nim"},
        {"lib/pkg/b.nim"},
        {"lib/pkg/a.nim"},
        {"lib/pkg/b.nim"},
        set(),
        {"lib/pkg/loc.nim"},
    ]
    # a relative path resolves from the importing file; a file's own module is no edge
    assert iga.nim_imports(b"import ../util\nimport a\n", "lib/pkg/b.nim", g) == [{"lib/util.nim"}, {"lib/pkg/a.nim"}]
    assert iga.nim_imports(b"import b\n", "lib/pkg/b.nim", g) == [set()]
    assert iga.nim_imports(b"", "lib/main.nim", g) == []


def test_hcl_local_module_source_names_a_directory(tmp_path):
    g = _group(
        tmp_path,
        {"main.tf": "", "modules/vpc/a.tf": "", "modules/vpc/b.tf": "", "modules/vpc/notes.txt": "", "env/x.tf": ""},
    )
    src = (
        b'# module "c" { source = "./modules/vpc" }\n'
        b'module "vpc" {\n  source = "./modules/vpc"\n  tags = { source = "./nope" }\n}\n'
        b'module "up" {\n  providers = { aws = aws }\n  source = "../modules/vpc"\n}\n'
        b'module "reg" {\n  source = "terraform-aws-modules/vpc/aws"\n}\n'
        b'module "git" {\n  source = "git::https://example.com/x.git"\n}\n'
        b'module "gone" {\n  source = "./missing"\n}\n'
        b'resource "aws_s3_object" "o" {\n  source = "./modules/vpc"\n}\n'
        b'locals {\n  t = <<EOT\nmodule "h" {\n  source = "./modules/vpc"\n}\nEOT\n}\n'
    )
    both = {"modules/vpc/a.tf", "modules/vpc/b.tf"}
    assert iga.hcl_imports(src, "main.tf", g) == [both, set(), set(), set(), set()]
    assert iga.hcl_imports(src, "env/x.tf", g) == [set(), both, set(), set(), set()]
    assert iga.hcl_imports(b"", "main.tf", g) == []
    own = b'module "m" {\n  source = "./"\n}\n'
    assert iga.hcl_imports(own, "modules/vpc/a.tf", g) == [{"modules/vpc/b.tf"}]


def test_r_source_by_path_and_library_by_local_package(tmp_path):
    g = _group(
        tmp_path,
        {
            "DESCRIPTION": "Package: mypkg\nTitle: x\n",
            "R/a.R": "",
            "R/b.R": "",
            "tests/helper.R": "",
            "tests/main.R": "",
            "tests/sub/util.R": "",
            "scripts/run.R": "",
        },
    )
    src = (
        b'# source("helper.R")\n'
        b'source("helper.R")\nsource("sub/util.R")\nsys.source(file = "../scripts/run.R", envir = e)\n'
        b'source(\'helper.R\', local = TRUE)\nsource(file.path(dir, "helper.R"))\nsource("/abs/x.R")\n'
        b'source("gone.R")\n'
        b"x <- \"\n source('helper.R')\n\"\n"
        b'library(mypkg)\nrequire("mypkg")\nrequireNamespace("mypkg", quietly = TRUE)\nlibrary(dplyr)\n'
        b"library(mypkg, character.only = TRUE)\nlibrary(pkg_var, character.only = TRUE)\nmypkg::f()\n"
    )
    pkg = {"R/a.R", "R/b.R"}
    assert iga.r_imports(src, "tests/main.R", g) == [
        {"tests/helper.R"},
        {"tests/sub/util.R"},
        {"scripts/run.R"},
        {"tests/helper.R"},
        set(),
        pkg,
        pkg,
        pkg,
        set(),
    ]
    assert iga.r_imports(b"", "tests/main.R", g) == []
    # the importing file is never its own target
    assert iga.r_imports(b"library(mypkg)\n", "R/a.R", g) == [{"R/b.R"}]
    assert iga.r_imports(b'source("helper.R")\n', "tests/helper.R", g) == [set()]


def test_r_call_inside_a_string_is_not_a_call(tmp_path):
    g = _group(tmp_path, {"DESCRIPTION": "Package: mypkg\n", "R/a.R": "", "x.R": ""})
    src = (
        b"lines <- c(\"library(mypkg)\", 'require(mypkg)')\n"
        b"y <- 'source(\"x.R\")'\n"
        b'z <- "say \\"library(mypkg)\\""\n'
        b'cat("it\'s"); library(mypkg)  # "library(mypkg)"\n'
        b'source("x.R")\n'
    )
    assert iga.r_imports(src, "main.R", g) == [{"R/a.R"}, {"x.R"}]


def test_r_duplicate_package_name_means_the_importers_own_package(tmp_path):
    g = _group(
        tmp_path,
        {
            "fx/one/DESCRIPTION": "Package: ok\n",
            "fx/one/R/f.R": "",
            "fx/two/DESCRIPTION": "Package: ok\n",
            "fx/two/t.R": "",
        },
    )
    assert iga.r_imports(b"library(ok)\n", "fx/one/t.R", g) == [{"fx/one/R/f.R"}]
    assert iga.r_imports(b"library(ok)\n", "fx/two/t.R", g) == [set()]  # its own package has no R/
    # no declaring package holds the importer: nothing picks one, even though only one has R/ files
    assert iga.r_imports(b"library(ok)\n", "elsewhere/t.R", g) == [set()]


@pytest.mark.parametrize(
    "call",
    ["library(ok)", 'library("ok")', "require(ok)", 'requireNamespace("ok")', "loadNamespace('ok')"],
)
def test_r_duplicate_package_name_in_every_package_spelling(tmp_path, call):
    g = _group(
        tmp_path,
        {
            "DESCRIPTION": "Package: top\n",
            "R/top.R": "",
            "fx/one/DESCRIPTION": "Package: ok\n",
            "fx/one/R/a.R": "",
            "fx/two/DESCRIPTION": "Package: ok\n",
            "fx/two/R/b.R": "",
            "fx/two/in/DESCRIPTION": "Package: ok\n",
            "fx/two/in/R/c.R": "",
            "solo/DESCRIPTION": "Package: solo\n",
            "solo/R/s.R": "",
        },
    )
    src = (call + "\n").encode()
    assert iga.r_imports(src, "fx/two/t.R", g) == [{"fx/two/R/b.R"}]
    assert iga.r_imports(src, "fx/two/in/t.R", g) == [{"fx/two/in/R/c.R"}]  # nearest holding package
    assert iga.r_imports(src, "fx/other/t.R", g) == [set()]
    # a name only one package declares, and the repo-root package, are named from anywhere
    assert iga.r_imports(src.replace(b"ok", b"solo"), "fx/other/t.R", g) == [{"solo/R/s.R"}]
    assert iga.r_imports(src.replace(b"ok", b"top"), "fx/other/t.R", g) == [{"R/top.R"}]


def test_crystal_requires_resolve_relative_glob_and_own_shard(tmp_path):
    g = _group(
        tmp_path,
        {
            "shard.yml": "name: gem\nversion: 1.0\n",
            "src/gem.cr": "",
            "src/gem/a.cr": "",
            "src/gem/b.cr": "",
            "src/gem/sub/c.cr": "",
            "src/gem/dir/dir.cr": "",
            "spec/helper.cr": "",
            "lib/other/shard.yml": "name: other\n",
        },
    )
    src = (
        b'# require "../src/gem"\nrequire "./a"\nrequire "./dir"\nrequire "./*"\nrequire "./**"\n'
        b'require "json"\nrequire "other"\nrequire "./gone"\ndoc = <<-X\n  require "./a"\n  X\n'
        b'q = \'"\'\nrequire "./b.cr"\n'
    )
    flat = {"src/gem/a.cr", "src/gem/b.cr"}
    assert iga.crystal_imports(src, "src/gem/main.cr", g) == [
        {"src/gem/a.cr"},
        {"src/gem/dir/dir.cr"},
        flat,
        flat | {"src/gem/sub/c.cr", "src/gem/dir/dir.cr"},
        set(),
        set(),
        set(),
        {"src/gem/b.cr"},
    ]
    shard = b'require "gem"\nrequire "gem/a"\nrequire "../src/gem"\n'
    assert iga.crystal_imports(shard, "spec/helper.cr", g) == [{"src/gem.cr"}, {"src/gem/a.cr"}, {"src/gem.cr"}]
    # the importing file is never its own target
    assert iga.crystal_imports(b'require "./a"\n', "src/gem/a.cr", g) == [set()]


def test_crystal_mixins_resolve_by_lexical_lookup_to_every_reopening_file(tmp_path):
    g = _group(
        tmp_path,
        {
            "src/util.cr": "module Util\nend\n",
            "src/ast/util.cr": "module App::AST::Util\n  extend self\nend\n",
            "src/ast/util/more.cr": "module App::AST\n  module Util\n  end\nend\n",
            "src/config.cr": "class App::Config\n  private module Rule(T)\n  end\nend\n",
            "spec/only.cr": "module OnlySpec\nend\n",
        },
    )
    src = (
        b"module App::AST::Style\n  class Check < Base\n    include Util\n    include(::Util)\n"
        b"    include Config::Rule(String)\n    include Comparable(T)\n    include OnlySpec\n    extend self\n"
        b"    include Util.build\n    # include Util\n    doc = <<-X\n      include Util\n      X\n  end\nend\n"
        b"include AST::Util\n"
    )
    both = {"src/ast/util.cr", "src/ast/util/more.cr"}
    # the last statement is outside `module App`, where `AST::Util` names nothing
    assert iga.crystal_imports(src, "src/style.cr", g) == [
        both,
        {"src/util.cr"},
        {"src/config.cr"},
        set(),
        set(),
        set(),
    ]
    assert iga.crystal_imports(b"include OnlySpec\n", "spec/a_spec.cr", g) == [{"spec/only.cr"}]


def test_css_imports_resolve_sass_partials_less_and_skip_urls(tmp_path):
    g = _group(
        tmp_path,
        {
            "s/_part.scss": "",
            "s/mix/_index.scss": "",
            "s/plain.css": "",
            "s/theme.less": "",
            "s/base.css": "",
        },
    )
    scss = (
        b'// @import "plain.css";\n/* @import "part"; */\n@import "part", "mix";\n@use "part" as p;\n'
        b'@forward "part" show a;\n@use "sass:math";\n@import url(plain.css);\n'
        b'@import url("https://x.test/a.css");\n@import "~pkg/a";\n@import "//x.test/b";\n@import "gone";\n'
        b'a { background: url(base.css) }\n@use "part" with ($a: "base.css");\n'
    )
    part = {"s/_part.scss"}
    assert iga.css_imports(scss, "s/main.scss", g) == [
        part,
        {"s/mix/_index.scss"},
        part,
        part,
        set(),
        {"s/plain.css"},
        set(),
        set(),
        set(),
        set(),
        part,
    ]
    assert iga.css_imports(b'@import (reference) "theme";\n', "s/main.less", g) == [{"s/theme.less"}]
    # plain CSS has no partials, no implied suffix and no line comments
    assert iga.css_imports(b'@import "part";\n@import url(base.css) screen;\n', "s/x.css", g) == [
        set(),
        {"s/base.css"},
    ]
    assert iga.css_imports(b'@import "base.css";\n', "s/base.css", g) == [set()]


def test_makefile_includes_every_operand_and_variable_led_tails(tmp_path):
    g = _group(
        tmp_path,
        {"a.mk": "", "sub/b.mk": "", "sub/c.mk": "", "build/rules.mk": "", "sub/Makefile": ""},
    )
    src = (
        b"# include ../a.mk\ninclude ../a.mk b.mk # c.mk\n-include c.mk\nsinclude build/rules.mk\n"
        b"include *.mk\ninclude $(TOP)/build/rules.mk\ninclude ${A}/${B}/rules.mk\ninclude $(CONFIG)\n"
        b"include $(call dir,x)/build/rules.mk\n\tinclude ../a.mk\ninclude \\\n  b.mk\n"
        b"include /etc/x.mk gone.mk\nincludes = a.mk\n"
    )
    rules = {"build/rules.mk"}
    assert iga.makefile_imports(src, "sub/Makefile", g) == [
        {"a.mk"},
        {"sub/b.mk"},
        {"sub/c.mk"},
        rules,
        {"sub/b.mk", "sub/c.mk"},
        rules,
        set(),  # ${A}/${B}/rules.mk: a variable inside the tail
        set(),
        rules,
        {"sub/b.mk"},
        set(),
        set(),
    ]
    assert iga.makefile_imports(b"include b.mk\n", "sub/b.mk", g) == [set()]


@needs_ts
def test_html_scripts_and_resource_links(tmp_path):
    g = _group(tmp_path, {"site/app.js": "", "site/s.css": "", "assets/r.js": "", "site/next.html": ""})
    src = (
        b'<!-- <script src="app.js"></script> -->\n<script src="app.js?v=1"></script>\n'
        b"<link rel='stylesheet' href='s.css#x'>\n<link rel=\"next\" href=\"next.html\">\n"
        b'<script src="/assets/r.js"></script>\n<script src="https://x.test/a.js"></script>\n'
        b'<script src="//x.test/a.js"></script>\n<script src="{{ url }}/app.js"></script>\n'
        b'<script>var s = \'<script src="app.js">\';</script>\n<a href="s.css">x</a>\n'
        b'<SCRIPT SRC=app.js></SCRIPT>\n<script src="gone.js"></script>\n'
    )
    assert iga.html_imports(src, "site/index.html", g) == [
        {"site/app.js"},
        {"site/s.css"},
        {"assets/r.js"},
        set(),
        set(),
        set(),
        {"site/app.js"},
        set(),
    ]


def test_ada_with_clauses_name_library_units(tmp_path):
    g = _group(
        tmp_path,
        {
            "a.ads": "-- package Fake is\npackage A is\n   package Inner is end Inner;\nend A;\n",
            "a.adb": "package body A is\nend A;\n",
            "a-b.ads": "private package A.B is\nend A.B;\n",
            "gen.ads": "generic\n   with procedure P;\npackage Gen is\nend Gen;\n",
            "run.adb": "procedure Run is\nbegin\n   null;\nend Run;\n",
            "v1/board.ads": "package Board is\nend Board;\n",
            "v2/board.ads": "package Board is\nend Board;\n",
        },
    )
    src = (
        b"--  with Gen;\nwith A;  use A;\nlimited with a.b;\nprivate with Gen, Run;\nwith Board;\n"
        b"with Ada.Text_IO;\nwith Inner;\n"
        b'package Main is\n   S : String := "; with A;";\n   type T is new A.U with null record;\n'
        b"   type V is tagged private;\n   procedure Q\n     with Inline;\n"
        b"   generic\n      with package G is new Gen (<>);\n   package H is end H;\nend Main;\n"
    )
    assert iga.ada_imports(src, "main.ads", g) == [
        {"a.ads"},
        {"a-b.ads"},
        {"gen.ads"},
        {"run.adb"},
        {"v1/board.ads", "v2/board.ads"},
        set(),
        set(),
    ]
    # a body's `with` of its own unit is not an edge to itself
    assert iga.ada_imports(b"with A;\n", "a.ads", g) == [set()]


def test_fsharp_open_names_a_module_and_load_a_script(tmp_path):
    g = _group(
        tmp_path,
        {
            "src/Core.fs": "namespace Lib\n\n[<AutoOpen>]\nmodule Core =\n    type Widget = { Id: int }\n    module Inner =\n        let x = 1\n",
            "src/Top.fs": "module internal Lib.Tools.Top\nmodule Alias = System.IO\nlet y = 2\n",
            "src/Json.fs": "namespace Lib.Json\n(* module Ghost\n (* nested *) *)\ntype Reader() = class end\n",
            "src/Quoted.fs": 'namespace Lib\nlet s = """\nmodule Phantom =\n"""\n',
            "scripts/dep.fsx": "let z = 3\n",
        },
    )
    src = (
        b"namespace Lib.App\n"
        b"open System\n"  # external
        b"open Lib.Core\n"
        b"open Core.Inner\n"  # relative to the enclosing namespace
        b"open Tools.Top\n"
        b"open Lib.Json\n"  # a namespace has no file (C7)
        b"open type Lib.Core.Widget\n"
        b"// open Lib.Core\n(* open Lib.Core\n (* x *)\n open Lib.Core *)\n"
        b"open Ghost\nopen Phantom\nopen Alias\n"
        b'let q = \'"\'\nlet s = @"c:\\"\nlet t = """\nopen Lib.Core\n#load "dep.fsx"\n"""\n'
    )
    core = {"src/Core.fs"}
    assert iga.fsharp_imports(src, "src/App.fs", g) == [
        set(),
        core,
        core,
        {"src/Top.fs"},
        set(),
        core,
        set(),
        set(),
        set(),
    ]
    script = b'#load "dep.fsx" "../src/Top.fs"\n#load @"missing.fsx"\n// #load "dep.fsx"\n'
    assert iga.fsharp_imports(script, "scripts/run.fsx", g) == [{"scripts/dep.fsx"}, {"src/Top.fs"}, set()]


def test_scheme_import_forms_name_libraries_and_included_files(tmp_path):
    g = _group(
        tmp_path,
        {
            "lib/a.sld": '(define-library (my a)\n (include-library-declarations "decl.scm")\n (include "a-impl.scm"))\n',
            "lib/a-impl.scm": "(define x 1)\n",
            "lib/decl.scm": "(export x)\n",
            "lib/b.sls": "#!r6rs\n(library (my b (1)) (export y) (import (rnrs)) (define y 2))\n",
            "lib/c.scm": "(define-module (my c)\n  #:use-module ((my a) #:select (x))\n  #:export (z))\n",
            "lib/ghost.scm": "; (define-library (my ghost))\n#| #| |# (define-library (my ghost)) |#\n'(define-library (my ghost))\n",
        },
    )
    src = (
        b"(import (scheme base) (only (my a) x) (prefix (except (my b (1)) y) b:)\n"
        b"        (for (library (my c)) run) (my ghost))\n"
        b"(use-modules (my c) ((my a) #:prefix p:))\n"
        b'; (import (my a))\n#| (import (my a)) |#\n#;(import (my a))\n\'(import (my a))\n"(import (my a))" #\\( #\\"\n'
        b"(cond-expand (chicken (import (my b))) (else (begin (import (my a)))))\n"
    )
    a, b, c = {"lib/a.sld"}, {"lib/b.sls"}, {"lib/c.scm"}
    assert iga.scheme_imports(src, "app/main.scm", g) == [set(), a, b, c, set(), c, a, b, a]
    # a cond-expand `(library (my a))` requirement does not make its file declare (my a)
    needs = "(define-library (my d) (cond-expand ((library (my a)) (import (my a))) (else)))\n"
    (tmp_path / "lib/d.sld").write_text(needs)
    g = iga.Group(g.files | {"lib/d.sld"}, tmp_path)
    assert iga.scheme_imports(b"(import (my a))", "app/main.scm", g) == [a]
    own = iga.scheme_imports((tmp_path / "lib/a.sld").read_bytes(), "lib/a.sld", g)
    assert own == [{"lib/decl.scm"}, {"lib/a-impl.scm"}]
    racket = b'(require racket/list "a-impl.scm" (only-in "c.scm" z) (prefix-in p: (file "decl.scm")) (quote m))\n'
    assert iga.scheme_imports(racket + b'(load "missing.scm")\n', "lib/main.rkt", g) == [
        {"lib/a-impl.scm"},
        c,
        {"lib/decl.scm"},
        set(),
    ]
    # an unclosed form and a very deep one are read without recursion
    assert iga.scheme_imports(b"(" * 5000 + b"import (my a)", "app/deep.scm", g) == [a]


def test_embedded_python_follows_the_python_rule():
    assert iga.EXTRACTORS["embedded_python"] is iga.python_imports


def test_sqlite_reads_dot_commands_and_attached_files(tmp_path):
    g = _group(tmp_path, {"db/sql/a.sql": "", "db/b c.sql": "", "db/data.csv": "", "db/aux.db": ""})
    src = (
        b".read a.sql\n"
        b".read './a.sql'\n"
        b'.read "../b c.sql"\n'
        b".import --csv ../data.csv t\n"
        b".read generated.sql\n"
        b".read |make-sql\n"
        b"  .read a.sql\n"  # a dot command starts its line
        b"ATTACH DATABASE '../aux.db' AS aux;\n"
        b"SELECT load_extension('crypto');\n"  # external
        b"-- ATTACH 'a.sql' AS x;\n/*\n.read a.sql\n*/\n"
        b"INSERT INTO t VALUES ('\n.read a.sql\n', 'ATTACH ''a.sql''');\n"
    )
    one = {"db/sql/a.sql"}
    expected = [one, one, {"db/b c.sql"}, {"db/data.csv"}, set(), {"db/aux.db"}, set()]
    assert iga.sqlite_imports(src, "db/sql/main.sql", g) == expected
    # a path written from a directory above the script (the shell's working directory)
    assert iga.sqlite_imports(b".read sql/a.sql\n", "db/sql/main.sql", g) == [one]


@pytest.mark.parametrize(
    ("token", "shape"),
    [
        ("./a", "relative-path"),
        ("../x/y.js", "relative-path"),
        ("..", "relative-path"),
        ("lodash/fp", "path-with-dirs"),
        ("'util/x.h'", "path-with-dirs"),
        ("A::B", "scoped-name"),
        ("A\\B", "scoped-name"),
        ("package:x/y.dart", "scoped-name"),
        ("a.b.Foo", "dotted-module"),
        (".foo", "dotted-module"),
        ("os", "bare-name"),
        ("", "no-token"),
        (None, "no-token"),
    ],
)
def test_import_shape_names_the_spelling(token, shape):
    assert iga.import_shape(token) == shape


def test_import_family_uses_the_token_that_spells_the_file():
    f = iga.import_family("fn:token-unresolved", {"src/foo.js"}, ["os", "../foo.js"])
    assert f == "fn:token-unresolved/relative-path"
    assert iga.import_family("fp:target-not-imported", {"a/b.py"}, ["os"]) == "fp:target-not-imported/no-token"
    assert iga.import_family("fn:capture-none-in-file", {"a/b.py"}, []) == "fn:capture-none-in-file/no-token"


def test_score_group_families_cover_every_fp_and_fn(tmp_path):
    files = {
        "pkg/__init__.py": "",
        "pkg/a.py": "import pkg.beta\nimport pkg.gamma\n",
        "pkg/beta.py": "",
        "pkg/gamma.py": "",
    }
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
    langs = {rel: "python" for rel in files}
    edges = {("pkg/a.py", "pkg/beta.py"), ("pkg/a.py", "pkg/__init__.py")}
    r = iga.score_group(tmp_path, langs, edges, ("python",), raw={"pkg/a.py": ["pkg.beta", "pkg.gamma"]})["python"]
    assert len(r["shapes"]) == len(r["causes"]) == len(r["fp"]) + len(r["fn"])
    assert "fn:token-unresolved/dotted-module" in r["shapes"]


def test_lua_require_does_not_fall_back_to_init_past_an_unscanned_module(tmp_path):
    """`require "lr.cmd"` loads cmd.lua; a scan that left cmd.lua out must not turn it into cmd/init.lua."""
    (tmp_path / "lr/cmd").mkdir(parents=True)
    (tmp_path / "lr/cmd.lua").write_text("return {}\n")
    (tmp_path / "lr/cmd/init.lua").write_text("return {}\n")
    scanned = iga.Group({"main.lua", "lr/cmd/init.lua"}, tmp_path)
    assert iga.lua_imports(b'require("lr.cmd")', "main.lua", scanned) == [set()]
    assert iga.lua_imports(b'require("lr.cmd.init")', "main.lua", scanned) == [{"lr/cmd/init.lua"}]


@pytest.mark.parametrize(
    "importer,truth,picks",
    [
        # one candidate sits beside the importer
        ("drivers/nrf51/adc.adb", {"drivers/nrf51/tasks.ads", "drivers/nrf52/tasks.ads"}, True),
        # parallel trees differing in one directory, whose name is on the importer's path
        ("devices/nrf52/dev.ads", {"svd/nrf51/rtc.ads", "svd/nrf52/rtc.ads"}, True),
        # a shared tree: no candidate's variant is on the path
        ("boards/common/sd.adb", {"svd/f40x/rcc.ads", "svd/f429x/rcc.ads"}, False),
        # the importer's path names both variants
        ("nrf51/nrf52/x.adb", {"svd/nrf51/rtc.ads", "svd/nrf52/rtc.ads"}, False),
        # trees differing in two directories, or in depth, are not C8's shape
        ("a/x/main.adb", {"a/p/q/u.ads", "b/r/q/u.ads"}, False),
        ("a/main.adb", {"a/p/u.ads", "b/u.ads"}, False),
        # two candidates beside the importer pick nothing
        ("p/main.adb", {"p/u.ads", "p/u2.ads"}, False),
        # a directory the candidates share (`src`) is not a pick
        ("demo/src/main.adb", {"one/src/board.ads", "two/src/board.ads"}, False),
    ],
)
def test_ada_several_files_cause_splits_on_what_the_importer_path_picks(importer, truth, picks):
    want = "fn:several-files-path-picks-one" if picks else "fn:several-files-no-path-pick"
    assert iga.ada_several_files_cause(importer, truth) == want


@pytest.mark.parametrize(
    "lang,name", [("ada", "fn:several-files-no-path-pick"), ("hcl", "fn:truth-names-several-files")]
)
def test_only_ada_splits_a_several_file_miss(tmp_path, monkeypatch, lang, name):
    (tmp_path / "m").write_text("")
    monkeypatch.setitem(iga.EXTRACTORS, lang, lambda src, rel, group: [{"x/u", "y/u"}])
    r = iga.score_group(tmp_path, {"m": lang}, set(), (lang,))[lang]
    assert [c for c, _, _ in r["causes"]] == [name]
