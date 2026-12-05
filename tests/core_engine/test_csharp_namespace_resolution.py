"""C# `using` directive masking and namespace / type import resolution tests."""

from __future__ import annotations

import time

from gitgalaxy.core.csharp_namespaces import blank_csharp_for_imports
from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.galaxyscope import extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_CSHARP = LANGUAGE_DEFINITIONS["csharp"]


REPO = {
    "Src/Acme.Json/Utilities/LinqBridge.cs": (
        "#if !HAVE_LINQ\n"
        "namespace Acme.Json.Utilities.LinqBridge\n"
        "{\n"
        "    internal static partial class Enumerable { }\n"
        "}\n"
        "namespace Acme.Json.Serialization\n"
        "{\n"
        "    public delegate void Action();\n"
        "    public delegate TResult Func<in T, out TResult>(T arg);\n"
        "}\n"
        "#endif\n"
    ),
    "Src/Acme.Json/Utilities/ReflectionUtils.cs": (
        "namespace Acme.Json.Utilities\n"
        "{\n"
        "    internal enum MemberTypes { Method = 8 }\n"
        "    public static class ReflectionUtils\n"
        "    {\n"
        "        public class NestedMeta { }\n"
        "    }\n"
        "}\n"
    ),
    "Src/Acme.Json/Schema/Extensions.cs": (
        "namespace Acme.Json.Schema\n{\n    public static class Extensions { }\n}\n"
    ),
    "Src/Acme.Json/Linq/Extensions.cs": ("namespace Acme.Json.Linq\n{\n    public static class Extensions { }\n}\n"),
    "Src/Common/Partials/DiagnosticMessage.cs": (
        "#if ACME_RUNNER\n"
        "namespace Acme.Runner.Common;\n"
        "#else\n"
        "namespace Acme.v3;\n"
        "#endif\n"
        "sealed partial class DiagnosticMessage { }\n"
    ),
    "Src/Runner.Common/Messages/DiagnosticMessage.cs": (
        "namespace Acme.Runner.Common;\npublic partial class DiagnosticMessage { }\n"
    ),
    "Src/Core/Messages/DiagnosticMessage.cs": ("namespace Acme.v3;\npublic partial class DiagnosticMessage { }\n"),
    "Src/Builder/Framework.cs": ("namespace Acme.BuildTools;\npublic record struct Framework(string Name);\n"),
    "Src/Runner/ConsoleRunner.cs": (
        "using Microsoft.Build.Framework;\n"  # external namespace: never Builder/Framework.cs
        "using Acme.Json.Utilities.LinqBridge;\n"  # whole-namespace using (C7): no edge
        "using NsAlias = Acme.Json.Utilities;\n"  # namespace alias (C7): no edge
        "using Action = Acme.Json.Serialization.Action;\n"  # delegate in LinqBridge.cs
        "using FuncStr = Acme.Json.Serialization.Func<int, string>;\n"  # generic delegate alias
        "using MemberTypes = Acme.Json.Utilities.MemberTypes;\n"  # enum in ReflectionUtils.cs
        "using static Acme.Json.Utilities.ReflectionUtils.NestedMeta;\n"  # nested -> owner
        "using SchemaExt = global::Acme.Json.Schema.Extensions;\n"  # disambiguates duplicate stem
        "using Diag = Acme.Runner.Common.DiagnosticMessage;\n"  # links both partial files
        "using S = string;\n"  # predefined keyword alias: no edge
        "using Pair = (int a, int b);\n"  # tuple alias: no edge
        "namespace Acme.Runner;\n"
        "public class ConsoleRunner\n"
        "{\n"
        "    public void Run()\n"
        "    {\n"
        '        var raw = """\n'
        "            using Fake = Acme.Json.Linq.Extensions;\n"
        '            """;\n'
        '        var verbatim = @"\n'
        "using Fake2 = Acme.Json.Linq.Extensions;\n"
        '";\n'
        "    }\n"
        "}\n"
    ),
    "Src/Scoped/RelativeImporter.cs": (
        "namespace Acme.Json.Utilities\n"
        "{\n"
        "    using static ReflectionUtils;\n"
        "    public class RelativeImporter { }\n"
        "}\n"
    ),
}

EXPECTED = {
    ("Src/Runner/ConsoleRunner.cs", "Src/Acme.Json/Utilities/LinqBridge.cs"),
    ("Src/Runner/ConsoleRunner.cs", "Src/Acme.Json/Utilities/ReflectionUtils.cs"),
    ("Src/Runner/ConsoleRunner.cs", "Src/Acme.Json/Schema/Extensions.cs"),
    ("Src/Runner/ConsoleRunner.cs", "Src/Common/Partials/DiagnosticMessage.cs"),
    ("Src/Runner/ConsoleRunner.cs", "Src/Runner.Common/Messages/DiagnosticMessage.cs"),
    ("Src/Scoped/RelativeImporter.cs", "Src/Acme.Json/Utilities/ReflectionUtils.cs"),
}


def _parsed(files: dict[str, str]) -> list[dict[str, object]]:
    rule = _CSHARP["rules"]["_dependency_capture"]
    return [
        {
            "path": rel,
            "lang_id": "csharp",
            "raw_imports": sorted(extract_raw_imports(rule, text, _CSHARP)),
            "functions": [],
            "classes": [],
        }
        for rel, text in files.items()
        if rel.endswith(".cs")
    ]


def _edges(tmp_path, files: dict[str, str]) -> set[tuple[str, str]]:
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    sensor = NetworkRiskSensor()
    sensor.root = str(tmp_path)
    return set(sensor.resolve_import_edges(_parsed(files)))


def test_csharp_namespace_and_type_imports_resolve_accurately(tmp_path):
    assert _edges(tmp_path, REPO) == EXPECTED


def test_production_importer_prefers_production_declaration_over_test_decoy(tmp_path):
    files = {
        "Src/Core/Widget.cs": "namespace Acme.Core;\npublic class Widget { }\n",
        "Tests/Core/Widget.cs": "namespace Acme.Core;\npublic partial class Widget { }\n",
        "Src/App/Program.cs": "using W = Acme.Core.Widget;\npublic class Program { }\n",
        "Tests/App/ProgramTests.cs": "using W = Acme.Core.Widget;\npublic class ProgramTests { }\n",
    }
    edges = _edges(tmp_path, files)
    assert ("Src/App/Program.cs", "Src/Core/Widget.cs") in edges
    assert ("Src/App/Program.cs", "Tests/Core/Widget.cs") not in edges
    assert ("Tests/App/ProgramTests.cs", "Src/Core/Widget.cs") in edges
    assert ("Tests/App/ProgramTests.cs", "Tests/Core/Widget.cs") in edges


def test_csharp_raw_verbatim_and_interpolated_strings_are_blanked_for_imports():
    src = (
        "// using Fake.LineComment;\n"
        "/*\nusing Fake.BlockComment;\n*/\n"
        'var raw = """\n'
        "using Fake.RawString;\n"
        '""";\n'
        'var rawInterp = $$"""\n'
        '{{ "inner" }}\n'
        "using Fake.RawInterpolated;\n"
        '""";\n'
        'var verbatim = @"quote ""escaped""\n'
        'using Fake.Verbatim;\n";\n'
        'var multiHole = $"prefix {\n'
        '    ToString("a\\nb")\n'
        '} suffix";\n'
        "using Real.Target;\n"
        "using Alias = global::Real.Generic<string>;\n"
    )
    tokens = extract_raw_imports(_CSHARP["rules"]["_dependency_capture"], src, _CSHARP)
    assert tokens == {"Real.Target", "Real.Generic"}


def test_csharp_blanker_preserves_newlines_and_scales_linearly():
    sample = 'var a = "x\\ny"; /* block\ncomment */\nvar b = """\nraw\n""";\n'
    masked = blank_csharp_for_imports(sample)
    assert len(masked) == len(sample)
    assert masked.count("\n") == sample.count("\n")

    payload = 'var s = "x";\n' * 4000 + '"""\nunterminated\n'
    t0 = time.thread_time()
    blank_csharp_for_imports(payload)
    assert time.thread_time() - t0 < 1.0
