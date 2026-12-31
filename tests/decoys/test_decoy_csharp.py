"""SOP-002-v1 gap-cell decoy suite for C# (#8863).

Protocol: docs/agents/decoy-spec-protocol.md (SOP-002-v1).
Covers only the code-stream families that had a rule in csharp.py but no decoy row
in tests/family_validity_baseline.json: auth_middleware, comprehensions, explicit_casts, import.
Nested block comments are NOT part of C# (ECMA-334): the first `*/` closes the comment, so the nested test asserts the code after it counts.
Every check runs through the real Prism.split_streams() + StructuralExtractor.splice()
pipeline. A known engine leak is locked as xfail(strict=True) with its issue; none is open now.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import family_decoy_runner as fdr
import family_validity_chart as fvc

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANG = "csharp"
_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
_EXTRACTOR = StructuralExtractor(_LANG, LANGUAGE_DEFINITIONS)


def _hits(family: str, src: str) -> int:
    ref = _PRISM.split_streams(src, _LANG)
    res = _EXTRACTOR.splice(
        code_stream=ref["code_stream"],
        comment_stream=ref["comment_stream"],
        raw_content=src,
    )
    return int((res.get("equations") or {}).get(family, 0))


# One authentic positive control per gap-cell family (Req C).
FAMILIES: dict[str, str] = {
    "auth_middleware": "app.UseAuthentication();",
    "comprehensions": "var r = items.Where(x => x > 1);",
    "explicit_casts": "var c = obj as Customer;",
    "import": "using System.Linq;",
}

# C# comment forms (ECMA-334 s6.3.3): `//`, XML doc `///`, delimited `/* */`, delimited doc `/** */`, multi-line.
COMMENT_FORMS: dict[str, str] = {
    "line": "// {s}\n",
    "xml_doc": "/// {s}\n",
    "xml_doc_summary": "/// <summary>\n/// {s}\n/// </summary>\n",
    "block": "/* {s} */\n",
    "doc_block": "/** {s} */\n",
    "multiline_block": "/*\n{s}\n*/\n",
}

STRING_LEADS = ['var u = "http://x";', 'var u = "a \\" b";', 'var u = @"http://x";', 'var u = $"{x}http://x";']

# G6: a keyword inside a string literal does not count (the `outside_literals` default, 2026-11-29).
STRING_COUNTS: dict[str, bool] = {
    "auth_middleware": False,
    "comprehensions": False,
    "explicit_casts": False,
    "import": False,
}

BOUNDARY_DECOYS: list[tuple[str, str]] = (
    [
        ("auth_middleware", d)
        for d in (
            "[MyAuthorize]\n",
            "[AuthorizeFoo]\n",
            "app.MyUseAuthentication();\n",
            "my_UseAuthentication();\n",
            "x.MyUseAuthorization();\n",
            "x.MySignInAsync(u);\n",
            "x.MySignOutAsync();\n",
            "x.MyCheckPasswordAsync(u, p);\n",
            "x.MyVerifyHashedPassword(u, h, p);\n",
            "x.MyIsInRole(r);\n",
            "my_IsInRole(r);\n",
        )
    ]
    + [
        ("comprehensions", d)
        for d in (
            "x.MySelect(f);\n",
            "x.Selectx(f);\n",
            "x.MyWhere(f);\n",
            "x.MyOrderBy(f);\n",
            "x.MyGroupBy(f);\n",
            "x.MyAggregate(f);\n",
            "x.MyAny(f);\n",
            "x.MyAll(f);\n",
            "x.MyToList();\n",
            "x.ToListX();\n",
            "x.MyToArray();\n",
            "x.MySelectMany(f);\n",
            "Select(f);\n",
            "myfrom x in xs\n",
            "var xfrom = 1;\n",
            "foreach (var x in xs) {\n",
        )
    ]
    + [
        ("explicit_casts", d)
        for d in (
            "var c = has Customer;\n",
            "var c = myas Customer;\n",
            "var c = obj as customer;\n",
        )
    ]
    + [
        ("import", d)
        for d in (
            "xusing System;\n",
            "myusing System;\n",
            "usings System;\n",
            "using_System;\n",
            "global_using System;\n",
            "using staticx System.Math;\n",
            "x.using System;\n",
        )
    ]
)

NEGATIVES: list = [
    # a definition named like an auth call is not a call site
    ("auth_middleware", "public Task SignInAsync(User u) {\n"),
    ("auth_middleware", "void UseAuthentication() {}\n"),
    # an authorization opt-out is not an auth gate
    ("auth_middleware", "[AllowAnonymous]\n"),
    # a foreach loop is not a query expression
    ("comprehensions", "foreach (var x in xs) {\n"),
    # type tests and generic constraints are not casts
    ("explicit_casts", "if (obj is Customer) go();\n"),
    ("explicit_casts", "if (obj is Customer c) go();\n"),
    ("explicit_casts", "where T : Customer\n"),
    ("explicit_casts", "using Alias = A.B;\n"),
    # #2875 contract C1: a using statement / declaration is a scope, not an import
    ("import", "using (var x = new Foo()) {\n"),
    ("import", "using var f = File.Open(p);\n"),
    # #9424: a parenthesised capitalised condition is not a cast (also after else / with extra blanks)
    ("explicit_casts", "if (IsReady) Run();\n"),
    ("explicit_casts", "if (DEBUG) Log();\n"),
    ("explicit_casts", "lock (Gate) Run();\n"),
    ("explicit_casts", "} else if (IsReady) Run();\n"),
    # #11123: a `(` glued to a name, an operator keyword or a binary operator after `)` is no cast
    ("explicit_casts", "var t = typeof(Customer);\n"),
    ("explicit_casts", "var t = typeof (Customer) ?? x;\n"),
    ("explicit_casts", "var n = sizeof (int) - 1;\n"),
    ("explicit_casts", "var v = default(int) - 1;\n"),
    ("explicit_casts", "M(Name)(x);\n"),
    ("explicit_casts", "Create<Foo>(Value)(x);\n"),
    ("explicit_casts", "var n = (Count) - 1;\n"),
    ("explicit_casts", "var b = (Value) is Customer;\n"),
    ("explicit_casts", "var r = (Kind) switch { _ => 1 };\n"),
    ("explicit_casts", "var b = (Value) != null;\n"),
    ("explicit_casts", "var v = (Value) ?? other;\n"),
    ("explicit_casts", "public void M(Customer)\nwhere T : new()\n"),
]


@pytest.mark.parametrize(
    "src",
    [
        "using System.Linq;",
        "global using System.Linq;",
        "using static System.Math;",
        "using Alias = System.Collections.Generic.List<int>;",
    ],
)
def test_csharp_import_directive_forms_fire(src: str):
    assert _hits("import", src + "\n") >= 1


# #11123: a conversion call is a cast (owner Q1, 2026-12-02)
CONVERSION_CALLS = [
    "var n = Convert.ToInt32(s);",
    "var b = Convert.FromBase64String(s);",
    "var o = Convert.ChangeType(v, type);",
    "var ok = Convert.TryFromBase64String(s, span, out n);",
    "var n = System.Convert.ToDouble(s);",
    "var n = global::System.Convert.ToByte(s);",
    "var n = BitConverter.ToInt32(bytes, 0);",
    "var b = BitConverter.GetBytes(n);",
    "var l = BitConverter.DoubleToInt64Bits(d);",
    "var n = int.Parse(s);",
    "var ok = Int64.TryParse(s, out var n);",
    "var d = DateTime.ParseExact(s, fmt, null);",
    "var ok = TimeSpan.TryParseExact(s, fmt, null, out t);",
    "var g = Guid.Parse(s);",
    "var e = Enum.Parse<Color>(s);",
    "var ok = Enum.TryParse(s, out Color c);",
    "var a = System.Net.IPAddress.Parse(s);",
    "var t = TimeSpan.FromSeconds(5);",
    "var d = DateTimeOffset.FromUnixTimeMilliseconds(ms);",
    "var e = Enum.ToObject(type, 1);",
    "var c = char.ConvertFromUtf32(n);",
    "var xs = nodes.Cast<SyntaxNode>();",
    "var xs = nodes?.Cast<(int, int)>().ToList();",
    # ruling 2026-12-28 (#12170, PR #12413): value-to-text is a conversion call
    "var t = x.ToString();",
]


@pytest.mark.parametrize(
    "src",
    [
        "public static int Parse(string s) => 0;",
        "var d = doc.Parse(s);",
        "var t = CSharpSyntaxTree.ParseText(s);",
        "var n = my.Convert.ToInt32(s);",
        "var n = MyConvert.ToInt32(s);",
        "var f = xs.Select(int.Parse);",
        "var n = nameof(Convert.ToInt32);",
        "var xs = nodes.OfType<SyntaxNode>();",
        "var m = buffer.AsMemory(0);",
        "Foo((a, b));",
        "M(x, (A, B));",
        "var f = xs.Select(((a, b)) => a);",
        "var n = sizeof(void*) + 1;",
        "var f = (delegate*<int, void>)) ;",
        'var s = "int.Parse(x) and Convert.ToInt32(y)";',
        "// var n = Convert.ToInt32(s);",
    ],
)
def test_csharp_non_conversions_do_not_count(src: str):
    assert _hits("explicit_casts", src + "\n") == 0


def test_csharp_cast_of_a_conversion_call_counts_both():
    assert _hits("explicit_casts", "var n = (int)Convert.ToDouble(s);\n") == 2


@pytest.mark.parametrize(
    ("family", "src"),
    [
        ("auth_middleware", "[Authorize]"),
        ("auth_middleware", '[Authorize(Roles = "Admin")]'),
        ("auth_middleware", "app.UseAuthorization();"),
        ("auth_middleware", "await s.SignInAsync(u);"),
        ("auth_middleware", "await s.SignOutAsync();"),
        ("auth_middleware", "await m.CheckPasswordAsync(u, p);"),
        ("auth_middleware", "h.VerifyHashedPassword(u, hash, p);"),
        ("auth_middleware", "if (user.IsInRole(r)) go();"),
        ("comprehensions", "var a = xs.Select(x => x);"),
        ("comprehensions", "var a = xs.ToList();"),
        ("comprehensions", "var a = xs.GroupBy(x => x);"),
        ("comprehensions", "var a = xs.SelectMany(x => x);"),
        ("explicit_casts", "var n = (int)x;"),
        ("explicit_casts", "if ((Customer) obj != null) Go();"),
        ("explicit_casts", "return (Customer) obj;"),
        ("explicit_casts", "foreach (var x in xs) total += (long) x;"),
        ("explicit_casts", "var n = (Customer) obj;"),
        ("explicit_casts", "var n = (uint)i;"),
        ("explicit_casts", "var o = (object)x;"),
        ("explicit_casts", "var l = (List<object>)v;"),
        ("explicit_casts", "var d = (Dictionary<string, List<int>>)v;"),
        ("explicit_casts", "var s = (Foo?)null;"),
        ("explicit_casts", "var a = (TKey[])v;"),
        ("explicit_casts", "var q = (Symbols.PE.Module)m;"),
        ("explicit_casts", "var g = (global::System.Int32)v;"),
        ("explicit_casts", "var p = (byte*)ptr;"),
        ("explicit_casts", "var n = (int)(y);"),
        ("explicit_casts", "var n = (int)-y;"),
        ("explicit_casts", 'var t = (string)@"a";'),
        ("explicit_casts", "var b = (bool)!flag;"),
        ("explicit_casts", "return(int)x;"),
        ("explicit_casts", "var v = o as string;"),
        ("explicit_casts", "var v = o as int?;"),
        ("explicit_casts", "var v = o as global::System.String;"),
        # #11123: tuple, function-pointer and pointer casts
        ("explicit_casts", "var t = ((int, int))o;"),
        ("explicit_casts", "var t = ((int Id, string Name)) o;"),
        ("explicit_casts", "var f = (delegate*<int, void>)p;"),
        ("explicit_casts", "var f = (delegate* unmanaged[Cdecl]<int, void>)p;"),
        ("explicit_casts", "var p = (void*)ptr;"),
        ("explicit_casts", "var p = (int*)&value;"),
        ("explicit_casts", "var n = (int)*p;"),
    ]
    + [("explicit_casts", src) for src in CONVERSION_CALLS],
)
def test_csharp_every_branch_fires(family: str, src: str):
    assert _hits(family, src + "\n") >= 1


@pytest.mark.parametrize("src", ["var x = (TSource)(object)value;", "_keys = (TKey[])(object)elements;"])
def test_csharp_chained_casts_count_both(src: str):
    assert _hits("explicit_casts", src + "\n") == 2


def test_csharp_nested_block_comment_does_not_nest():
    """C# block comments do NOT nest: the first `*/` closes, so the code after it is real code and counts (passes)."""
    for family, snippet in FAMILIES.items():
        assert _hits(family, f"/* a /* b */\n{snippet}\n*/\n") >= 1, family


def test_csharp_covers_the_gap_cell_families():
    families, _, defined = fvc.engine_grid()
    keys = {f.key for f in families} - fdr.NON_DECOY_FAMILIES
    assert set(FAMILIES) <= (defined[_LANG] & keys)


def test_csharp_baseline_has_sop002_rows():
    path = Path(__file__).resolve().parents[1] / "family_validity_baseline.json"
    rows = json.loads(path.read_text())["decoys"][_LANG]
    for family in FAMILIES:
        assert rows[family]["protocol"] == "SOP-002-v1", family
        assert rows[family]["keyword"] == FAMILIES[family], family


@pytest.mark.parametrize(("family", "snippet"), sorted(FAMILIES.items()))
def test_csharp_positive_control_and_comment_forms(family: str, snippet: str):
    # G1: the authentic snippet fires.
    assert _hits(family, snippet + "\n") >= 1, f"G1 failed for csharp.{family}: {snippet!r}"
    # G2 (Req A): every comment form of the spec hides it.
    for name, form in COMMENT_FORMS.items():
        assert _hits(family, form.format(s=snippet)) == 0, f"G2 {name} comment leak for csharp.{family}"
    # G4: inline trailing comments add nothing over a sentinel baseline.
    base_sl = _hits(family, "int x = 1; // SENTINEL_NOOP\n")
    assert _hits(family, f"int x = 1; // {snippet}\n") <= base_sl, "inline // leak"
    base_blk = _hits(family, "int x = 1; /* SENTINEL_NOOP */\n")
    assert _hits(family, f"int x = 1; /* {snippet} */\n") <= base_blk, "inline /* */ leak"
    # G6b: a comment-like URL in a string must not swallow or leak the comment after it.
    for lead in STRING_LEADS:
        base = _hits(family, lead + " // SENTINEL_NOOP\n")
        assert _hits(family, f"{lead} // {snippet}\n") <= base, f"G6b string-comment leak ({lead})"


@pytest.mark.parametrize(("family", "snippet"), sorted(FAMILIES.items()))
def test_csharp_string_literal_behaviour(family: str, snippet: str):
    """G6: a keyword inside a string literal does not count for any family (the `outside_literals` default)."""
    counted = _hits(family, f'x = "{snippet}";\n') >= 1
    assert counted is STRING_COUNTS[family]


@pytest.mark.parametrize(("family", "decoy"), BOUNDARY_DECOYS)
def test_csharp_all_branch_word_boundaries(family: str, decoy: str):
    """Req B: every alternation branch with an identifier prefix / suffix or a non-matching shape gives 0 hits."""
    assert _hits(family, decoy) == 0, f"csharp.{family} leaks on {decoy!r}"


def test_csharp_scraped_branch_boundaries():
    """Req B: scraped literal branches of each rule, embedded in a longer identifier, give 0 hits."""
    rules = LANGUAGE_DEFINITIONS[_LANG]["rules"]
    leaks: list[tuple[str, str, str]] = []
    for fam in sorted(FAMILIES):
        for cand in fdr.scrape_candidates(rules[fam].pattern, fam):
            if not re.match(r"^[A-Za-z_][A-Za-z0-9_]{1,40}$", cand):
                continue
            bare_ctx = next((c for c in (cand, f"{cand}(x)") if _hits(fam, c + "\n") > 0), None)
            if bare_ctx is None:
                continue
            decoy = f"my_{cand}(x)\n" if "(x)" in bare_ctx else f"my_{cand}_val\n"
            if _hits(fam, decoy) > 0:
                leaks.append((fam, cand, decoy.strip()))
    assert leaks == [], f"csharp scraped-branch boundary leaks: {leaks}"


@pytest.mark.parametrize(("family", "negative_src"), NEGATIVES)
def test_csharp_negative_controls(family: str, negative_src: str):
    """Req D: constructs the family contract says must not count."""
    assert _hits(family, negative_src) == 0
