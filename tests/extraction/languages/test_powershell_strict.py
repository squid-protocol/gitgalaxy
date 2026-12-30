"""powershell strict structural-signature coverage.

Migrated out of tests/core_engine/test_language_standards_strict.py, then
colocated here in tests/extraction/languages/ alongside the extraction
gauntlets' own test_<lang>.py files (the `_strict` suffix on this filename
avoids a basename collision between the two under pytest's default import
mode). See tests/core_engine/test_language_standards_strict.py's git history
for the original single-file layout and section banners (Issue references, etc).
"""

import re
import sys
from pathlib import Path

import pytest

from gitgalaxy.galaxyscope import extract_raw_imports, requires_directive_tokens
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore
from _timing import assert_scales_linearly  # noqa: E402 # type: ignore

# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# POWERSHELL: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #604)
# ==============================================================================


POWERSHELL_RULES = LANGUAGE_DEFINITIONS["powershell"]["rules"]


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# POWERSHELL: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #604)
# ==============================================================================


_POWERSHELL_SIMPLE_CASES = [
    # (signature, positive snippet, text expected to NOT match / None to skip)
    ("branch", "if ($x) {", "$breakpointHandler = $null"),
    ("args", "function foo($x) {", "if ($x -eq $y) {"),
    ("structural_boundaries", "function foo {", "$processId = 123"),
    ("func_start", "function Foo {", "if ($x) {"),
    ("class_start", "class Foo {", "# class Foo (deprecated)"),
    ("safety", "try { risky() } catch {}", "-ErrorAction SilentlyContinue"),
    ("safety_bypasses", "Out-Null", "-ErrorAction Stop"),
    ("high_risk_execution", "Invoke-Expression $cmd", "Invoke-Command -ScriptBlock {}"),
    ("io", "Get-Content $path", "Get-ChildItem $path"),
    ("api", "Export-ModuleMember -Function Foo", "hidden Foo() { }"),
    ("state_mutation", "$x = 5", "$x -eq 5"),
    ("dead_code", "# function Foo {}", "# just a note"),
    ("doc", ".SYNOPSIS", "$PSCmdlet.ParameterSetName"),
    ("test", "Should -Be 5", "# It works correctly in most cases"),
    ("concurrency", "Start-Job { Get-Process }", "Start-Process notepad.exe"),
    ("ui_framework", "Out-GridView", "[System.Windows.Media.Colors]::Blue"),
    ("closures", "$x | ForEach-Object { $_.Name }", "if ($x) {"),
    ("globals", "$global:x = 1", "$local:x = 1"),
    ("decorators", "[Parameter(Mandatory=$true)]", "[ValidateNotNull()]"),
    ("generics", "[List[int]]::new()", "[int]$x"),
    ("comprehensions", "$x | Where-Object { $_ -gt 5 }", "$x | Sort-Object"),
    ("scientific", "[Math]::Sqrt(4)", "[Math]::E"),
    ("reflection_metaprogramming", "Add-Type -TypeDefinition $src", "Add-Member -MemberType NoteProperty"),
    ("import", "Import-Module Foo", "Update-Module Foo"),
    ("ownership", "# Author: Jane Doe", "# Reviewed by: Jane Doe"),
    ("planned_debt", "# TODO: refactor", "# See our TODOS backlog for details"),
    ("fragile_debt", "# HACK: workaround", "# This code is hacky in places"),
    ("spec_exposure", "[SPEC-123]", "[specification]"),
    ("ssr_boundaries", "New-PodeServer", "New-Object System.Net.WebClient"),
    (
        "events",
        "New-Event -SourceIdentifier Foo",
        "Register-ObjectEvent $obj EventName",
    ),  # ruling 2026-12-29 (#12170): a hookup is listeners'
    ("dependency_injection", "Get-Service Foo", "Get-Process Foo"),
    ("pointers", "[IntPtr]::Zero", "[int]$x"),
    (
        "memory_alloc",
        "[System.Runtime.InteropServices.Marshal]::AllocHGlobal(10)",
        "[System.Runtime.InteropServices.Marshal]::FreeHGlobal($ptr)",
    ),
    # ruling 2026-12-27 (#12170): Write-Verbose writes to a diagnostic stream, debug_prints' alone
    ("telemetry", "Write-Log 'msg'", "Write-Verbose 'msg'"),
    ("debug_prints", "Write-Host 'msg'", "Write-Output 'msg'"),
    ("explicit_casts", "[int]$x", "[IntPtr]::Zero"),
    ("panics_and_aborts", "throw 'error'", "-ErrorAction SilentlyContinue"),
    ("thread_sleeps", "Start-Sleep 5", "Start-Process notepad.exe"),
    ("bitwise_ops", "$a -band $b", "$x = -not $flag"),
    (
        "sync_locks",
        "[System.Threading.Monitor]::Enter($lock)",
        "$m = [System.Threading.Mutex]::new()",
    ),  # #12202: an atomic op is a site
    ("immutability_locks", "New-Variable Foo -Option Constant", "New-Variable Foo -Value 5"),
    ("cleanup", "Remove-Item $path", "$items.Remove($x)"),
    ("encapsulation", "hidden [int] $x", "$isHiddenFlag = $true"),
    ("listeners", "Register-ObjectEvent $obj EventName", "New-Event -SourceIdentifier Foo"),
    ("test_skip", "It 'test' -Skip", "$skippedTests = 0"),
    ("serialization_parsing", "ConvertFrom-Json $str", "Export-Clixml -Path out.xml -InputObject $obj"),
    ("regex_execution", "$x -match $pattern", "$x -eq $y"),
    ("time_date_logic", "Get-Date", "Get-Item $path"),
    ("ipc_rpc_bridges", "Invoke-Command -ScriptBlock {}", "Invoke-Expression $cmd"),
    # --- DEEP ADVERSARIAL CASES ---
    ("branch", "if($x){", "$if = 1"),
    ("branch", "$x = $y ?? $z", "$a = 123"),
    ("branch", "$x = $y ? 1 : 2", "$status = ${?}"),
    ("branch", "Get-Process | ? Name -eq 'pwsh'", "Get-Process"),
    ("branch", "Get-Process | ?{$_.Name -eq 'pwsh'}", "$branch = 1"),
    ("args", "param ( [int]$x, [string]$y )", "if ($x -eq $y) {"),
    ("args", "function global:Foo($x) {", "while ($true) {"),
    ("args", "hidden [int] Foo($a) {", "hidden $myVar = 5"),
    ("args", "static [string] Bar($b, $c) {", "foreach ($x in $y) {"),
    ("args", "hidden static [System.Collections.Generic.List[int]] GetItems($d) {", "switch ($x) {"),
    ("args", "[void] DoThing( $a, $b ) {", "$x = Foo($y) {"),
    ("func_start", "function global:Foo {", "if ($x) {"),
    ("func_start", "hidden Foo() {", "$hiddenVar = 1"),
    ("func_start", "[int] Foo() {", "while ($true) {"),
    ("func_start", "hidden [int] Foo() {", "foreach ($x in $y) {"),
    ("func_start", "hidden static [int] Foo() {", "switch ($x) {"),
    ("func_start", "static [int] Foo() {", "if ($x -eq $y) {"),
    ("class_start", "class Foo {", "$class = 'math'"),
    ("class_start", "enum MyEnum {", "Get-Class"),
    ("class_start", "   class Bar {", "# class Bar"),
    ("class_start", "class  SpacedClass  {", "classy"),
    ("structural_boundaries", "process {", "$process = 123"),
    ("structural_boundaries", "begin {", "Get-Process"),
    ("structural_boundaries", "end {", "$obj.process()"),
    ("structural_boundaries", "clean {", "Invoke-Clean"),
    ("structural_boundaries", "using namespace System.Math", "New-Item -ItemType class"),
]

# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# POWERSHELL: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #604)
# ==============================================================================


@pytest.mark.parametrize("signature,positive,negative", _POWERSHELL_SIMPLE_CASES)
def test_powershell_signature_positive_and_negative(signature, positive, negative):
    pattern = POWERSHELL_RULES[signature]
    assert pattern is not None, f"powershell's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"powershell {signature!r} failed to match its own documented positive case"
    if negative is not None:
        assert not pattern.search(negative), (
            f"powershell {signature!r} incorrectly matched an excluded/negative case: {negative!r}"
        )


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# POWERSHELL: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #604)
# ==============================================================================


def test_powershell_concurrency_parallel_leading_boundary_regression():
    """
    Regression test: `-Parallel` starts with `-` (non-word), so the
    shared leading \\b could only fire when a word char immediately
    preceded the `-` -- never true for how this ForEach-Object flag is
    actually written (always preceded by whitespace). PS7's parallel
    pipeline feature never matched at all.
    """
    pattern = POWERSHELL_RULES["concurrency"]
    assert pattern.search("1..10 | ForEach-Object -Parallel { $_ }"), "-Parallel still didn't match"
    assert pattern.search("Start-Job { Get-Process }")
    assert pattern.search("[System.Management.Automation.RunspaceFactory]::CreateRunspacePool()")


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# POWERSHELL: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #604)
# ==============================================================================


def test_powershell_import_dot_sourcing_leading_boundary_regression():
    """
    Regression test: the dot-sourcing alternative (`. .\\script.ps1`)
    starts with `.` (non-word), so the shared leading \\b could only fire
    when a word char immediately preceded the `.` -- never true for how
    dot-sourcing is actually written (always preceded by whitespace or a
    line start). This common PowerShell module-loading idiom never
    matched at all.
    """
    pattern = POWERSHELL_RULES["import"]
    assert pattern.search(". .\\script.ps1"), "dot-sourcing still didn't match"
    assert pattern.search(". ./lib/helpers.ps1")
    assert pattern.search("Import-Module Foo")


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# POWERSHELL: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #604)
# ==============================================================================


def test_powershell_regex_execution_operators_leading_boundary_regression():
    """
    Regression test: `-match`/`-replace`/`-split` all start with `-`
    (non-word), so the shared leading \\b could only fire when a word
    char immediately preceded the `-` -- never true for how these
    operators are actually written (always preceded by whitespace, after
    the left-hand operand). PowerShell's three most common native regex
    operators never matched at all.
    """
    pattern = POWERSHELL_RULES["regex_execution"]
    assert pattern.search("$x -match $pattern"), "-match still didn't match"
    assert pattern.search("$x -replace 'a', 'b'")
    assert pattern.search("$x -split ','")
    assert pattern.search("Select-String -Pattern $p")
    assert pattern.search("[regex]::Match($x, $p)")


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# POWERSHELL: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #604)
# ==============================================================================


def test_powershell_func_start_generic_return_type_regression():
    """
    Regression test: the return-type bracket class `[^\\]]+` couldn't
    represent one level of nested brackets, so a PS class method with a
    generic .NET return type never matched at all, unlike the identical
    non-generic form which did.
    """
    pattern = POWERSHELL_RULES["func_start"]
    assert pattern.search("[Dictionary[string,int]] GetMap() {"), "generic return type still didn't match"
    assert pattern.search("[System.Collections.Generic.List[string]] GetItems() {")
    assert pattern.search("[int] GetValue() {"), "non-generic return type regressed"
    assert pattern.search("function Foo() {")


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# POWERSHELL: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #604)
# ==============================================================================


def test_powershell_closures_redos_immunity():
    """
    Regression test for a confirmed real O(n^2) ReDoS: the unbounded
    `[^}]*` before the closing `}`, combined with unanchored search, is
    quadratic on payloads with many `{` and no matching `}` (each of the
    n starting positions scans ~n chars before failing). Confirmed
    genuine O(n^2) scaling (~0.002s/0.007s/0.03s/0.11s/0.46s at
    n=2k/4k/8k/16k/32k, ~4x per doubling) before being bounded.
    """
    pattern = POWERSHELL_RULES["closures"]
    poison = "{" * 80000
    assert_redos_immune(pattern, poison, timeout_sec=3.0)

    assert pattern.search("$x | % { $_.Name }")
    assert pattern.search("$sb = { param($x, $y) $x + $y }")
    assert pattern.search("Get-ChildItem | Where-Object { $_.Length -gt 100 }")


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# POWERSHELL: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #604)
# ==============================================================================


def test_powershell_ambiguity_sweep_shared_literals_are_not_bugs():
    """
    Documents the automated ambiguity sweep's findings for powershell
    (class_start<->dead_code on 'class', dead_code<->func_start on
    'function', decorators<->doc on 'parameter') -- all confirmed false
    positives via direct empirical verification: dead_code requires an
    immediately-preceding `#`/`<#` comment marker before the keyword,
    which class_start/func_start's line-start anchors (`^[ \\t]*`)
    structurally exclude (a comment marker is never whitespace), so a
    live declaration and its commented-out form never collide. Similarly,
    decorators' `[Parameter(...)]` attribute syntax and doc's
    `.PARAMETER` comment-based help token are structurally distinct (one
    requires a bracket-wrapped call with parens, the other a leading dot)
    and never match the same text.
    """
    class_start = POWERSHELL_RULES["class_start"]
    func_start = POWERSHELL_RULES["func_start"]
    dead_code = POWERSHELL_RULES["dead_code"]
    decorators = POWERSHELL_RULES["decorators"]
    doc = POWERSHELL_RULES["doc"]

    live_class = "class Foo { }"
    assert class_start.search(live_class)
    assert not dead_code.search(live_class)
    commented_class = "# class Foo { }"
    assert dead_code.search(commented_class)
    assert not class_start.search(commented_class)

    live_func = "function Do-Thing { }"
    assert func_start.search(live_func)
    assert not dead_code.search(live_func)
    commented_func = "# function Do-Thing { }"
    assert dead_code.search(commented_func)
    assert not func_start.search(commented_func)

    attribute = "[Parameter(Mandatory=$true)]"
    assert decorators.search(attribute)
    assert not doc.search(attribute)
    comment_help = ".PARAMETER Name"
    assert doc.search(comment_help)
    assert not decorators.search(comment_help)


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# POWERSHELL: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #604)
# ==============================================================================


def test_powershell_explicit_casts_and_pointers_no_false_collision():
    """
    Known ambiguity pattern from the issue template (C-style cast syntax
    overlapping pointer-type tokens): powershell's explicit_casts
    (`[int]`/`[string]`/etc.) and pointers (`[IntPtr]`/`[UIntPtr]`/
    `[ref]`) use disjoint bracketed-keyword sets and never match the
    same text.
    """
    casts = POWERSHELL_RULES["explicit_casts"]
    pointers = POWERSHELL_RULES["pointers"]
    assert casts.search("[int]$x")
    assert not casts.search("[IntPtr]::Zero"), "explicit_casts incorrectly matched an IntPtr token"
    assert pointers.search("[IntPtr]::Zero")
    assert not pointers.search("[int]$x"), "pointers incorrectly matched an explicit cast"


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# POWERSHELL: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #604)
# ==============================================================================


def test_powershell_test_and_regex_execution_intentional_overlap():
    """
    Known ambiguity pattern from the issue template (test-assertion
    syntax overlapping regex-execution operators): unlike the
    explicit_casts/pointers pair above, this one is a genuine, intentional
    overlap rather than a false collision. Pester's `Should -Match`
    assertion literally performs a regex match under the hood, so a line
    like `Should -Match 'foo'` is correctly classified as both a test
    assertion AND regex execution -- both signatures are expected to fire
    on the same text, and that is not a bug.
    """
    test = POWERSHELL_RULES["test"]
    regex_execution = POWERSHELL_RULES["regex_execution"]
    pester_match_assertion = "Should -Match 'foo'"
    assert test.search(pester_match_assertion)
    assert regex_execution.search(pester_match_assertion)


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# POWERSHELL: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #604)
# ==============================================================================


def test_powershell_func_start_and_generics_no_false_collision():
    """
    Known ambiguity pattern from the issue template (function-signature
    type annotations overlapping generic type-parameter syntax):
    func_start's return-type form correctly recognizes non-generic and
    (after the fix above) generic return types on class methods, while
    generics' own signature (which requires a bracket immediately
    followed by another `[...]]`) does not fire on the plain non-generic
    form, so the two only co-fire on text that is genuinely both a
    function start and a generic type usage.
    """
    func_start = POWERSHELL_RULES["func_start"]
    generics = POWERSHELL_RULES["generics"]

    plain_method = "[int] GetValue() {"
    assert func_start.search(plain_method)
    assert not generics.search(plain_method)

    generic_method = "[Dictionary[string,int]] GetMap() {"
    assert func_start.search(generic_method)
    assert generics.search(generic_method)


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# POWERSHELL: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #604)
# ==============================================================================


def test_powershell_bitwise_ops_and_closures_no_false_collision():
    """
    Known ambiguity pattern from the issue template (bitwise-operator
    tokens overlapping closure/scriptblock brace syntax): powershell's
    bitwise_ops uses distinct `-band`/`-bor`/`-bxor`/`-bnot`/`-shl`/`-shr`
    operator tokens, structurally unrelated to closures' `{ ... }`
    scriptblock delimiters, so neither fires on text containing only the
    other's construct.
    """
    bitwise_ops = POWERSHELL_RULES["bitwise_ops"]
    closures = POWERSHELL_RULES["closures"]

    assert bitwise_ops.search("$a -band $b")
    assert not closures.search("$a -band $b")

    assert closures.search("$x | % { $_.Name }")
    assert not bitwise_ops.search("$x | % { $_.Name }")


def test_powershell_return_not_counted_as_branch_regression():
    """#2545: `return` must not phantom-count as a branch. Still tracked under
    structural_boundaries (`(?:return|exit)\\b`)."""
    branch = POWERSHELL_RULES["branch"]
    structural = POWERSHELL_RULES["structural_boundaries"]

    assert not branch.search("return $x"), "bare return must not count as branch"
    assert not branch.search("function f { return 1 }"), "return in a real function must not count as branch"
    assert branch.search("if ($x) { return 1 }"), "the real if must still count as branch"
    assert len(branch.findall("if ($x) { return 1 }")) == 1, "only the if should match, not the return"
    assert structural.search("return $x"), "return must still be tracked via structural_boundaries"


def test_powershell_api_no_control_flow_false_positives():
    """#2656, superseded by #2730: the api rule's bare-identifier alternative
    (`^<name>(`) lacked keyword exclusions, so control-flow lines ('param(',
    'if (', 'switch (') miscounted as API surface. #2656 added an exclusion
    set; #2730 removed the alternative outright, because `<name>(` at the
    start of a PowerShell line is a .NET method CALL or a statement -- a
    reference to a name, never a declaration that publishes one (a function
    is declared `function Name`, a class method `[type] Name(`). #2656's
    exclusion set could not even hold its own line: it is lowercase while
    the pattern is `re.I`, so `If (` and `Param(` matched anyway. All 61 of
    its matches across the language-crucible corpus were statements.

    The control-flow cases below must therefore still not match, and now
    neither may a bare call. `Export-ModuleMember` -- PowerShell's actual
    published surface -- must still match."""
    api = POWERSHELL_RULES["api"]

    # Must NOT count as API
    assert not api.search("param("), "param( must not count as API"
    assert not api.search("if ($x) {"), "if ( must not count as API"
    assert not api.search("switch ($x) {"), "switch ( must not count as API"
    assert not api.search("while ($true) {"), "while ( must not count as API"
    # #2656's exclusion set was case-mismatched against its own re.I pattern.
    assert not api.search("If ("), "If ( must not count as API"
    assert not api.search("Param("), "Param( must not count as API"
    # #2730: a bare call is a reference, not a declaration.
    assert not api.search("GetFoo ("), "a bare call must not count as API"
    assert not api.search("return (Get-PSOptions).Output"), "return ( must not count as API"
    assert not api.search("throw ($packages | Out-String)"), "throw ( must not count as API"

    # Must STILL count as API
    assert api.search("Export-ModuleMember -Function 'Get-Foo'"), "Export-ModuleMember must count as API"
    assert api.search("New-Alias -Name gf -Value Get-Foo"), "New-Alias must count as API"
    assert api.search("[CmdletBinding()]"), "CmdletBinding must count as API"


def test_powershell_calls_out_strict():
    powershell = LANGUAGE_DEFINITIONS["powershell"]
    calls_out = powershell["rules"]["calls_out"]
    ignore = powershell["rules"]["_calls_out_ignore"]

    # 1. Positives
    assert calls_out.findall("    probe_branch") == ["probe_branch"]
    assert calls_out.findall("    probe_io") == ["probe_io"]
    assert calls_out.findall("    probe_risk") == ["probe_risk"]
    assert calls_out.findall("Write-Verbose 'hello'") == ["Write-Verbose"]

    # 2. Negatives (ignored keywords)
    assert all(c.casefold() in ignore for c in calls_out.findall("param($flag)"))
    assert all(c.casefold() in ignore for c in calls_out.findall("begin {"))
    assert all(c.casefold() in ignore for c in calls_out.findall("foreach ($x in $y) {"))

    # 3. Capture groups
    assert calls_out.groups == 1

    # 4. ReDoS immunity
    payload = " " * 100000 + "probe_branch"
    assert_redos_immune(calls_out, payload)


_ARGS_SPAN_CASES = [
    # (source, expected span of the parameter list)
    ('param(\n    [ValidatePattern("^v(-\\w+(\\.\\d{1,2})?)?$")]\n    [string]$Tag,\n    [switch]$Clean\n)', None),
    ("function Foo([ValidateSet('a)', 'b')] $x, $y) {", "([ValidateSet('a)', 'b')] $x, $y)"),
    ('function Foo([ValidatePattern("(")] $x) {', '([ValidatePattern("(")] $x)'),
    ("param($c = (Get-A (Get-B)), $d)", "($c = (Get-A (Get-B)), $d)"),
    (
        "function Bar {\n    param(\n        [string]$a,\n        [int]$b\n    )\n}",
        "(\n        [string]$a,\n        [int]$b\n    )",
    ),
]


@pytest.mark.parametrize("source,span", _ARGS_SPAN_CASES)
def test_powershell_args_param_list_nesting_and_strings_regression(source, span):
    """#3303: the parameter list is matched whole past three paren levels and past parens inside strings."""
    m = POWERSHELL_RULES["args"].search(source)
    assert m, source
    got = next(g for g in m.groups()[1::2] if g) if m.group(1) is None else m.group(2)
    if span is not None:
        assert got == span
    else:
        assert got.endswith("[switch]$Clean\n)")


def test_powershell_args_unterminated_string_and_bare_call_do_not_match():
    pattern = POWERSHELL_RULES["args"]
    assert not pattern.search("Foo($a, $b)")
    assert not pattern.search('function Foo([ValidatePattern("x) {')


def test_powershell_args_redos_immunity():
    pattern = POWERSHELL_RULES["args"]
    assert_redos_immune(pattern, "param(" + '"' * 40000, timeout_sec=3.0)
    assert_redos_immune(pattern, "param(" + "(" * 40000, timeout_sec=3.0)
    assert_redos_immune(pattern, "function f(" + "'a" * 20000, timeout_sec=3.0)


# ==============================================================================
# #8903: branch must not count `[switch]` types or ForEach-Object; closures only
# scriptblock values, never function/if/else bodies or hashtables.
# ==============================================================================


@pytest.mark.parametrize(
    "src, n",
    [
        ("function ps_switch_type { param([switch]$s) 1 }", 0),
        ("param([switch[]]$s)", 0),
        ("function ps_not { param($x) return -not $x }", 0),
        ("function ps_foreach_obj { 1 | ForEach-Object { $_ } }", 0),
        ("foreach ($i in $l) { $i }", 1),
        ("switch ($x) { 1 { 'a' } }", 1),
        ("if ($a) { 1 } else { 2 }", 2),
    ],
)
def test_powershell_branch_is_a_statement_not_a_type_or_cmdlet_8903(src, n):
    assert len(POWERSHELL_RULES["branch"].findall(src)) == n


@pytest.mark.parametrize(
    "src, n",
    [
        ("function ps_write_output { Write-Output 1 }", 0),
        ("if ($x) { 1 } else { 2 }", 0),
        ("$h = @{ a = 1 }", 0),
        ("function f { param($a) $a }", 0),
        ("$f = { param($a) $a }", 1),
        ("1 | ForEach-Object { $_ }", 1),
        ("Start-Job { Get-Process }", 1),
        ("Invoke-Command -ScriptBlock { 1 }", 1),
    ],
)
def test_powershell_closures_are_scriptblock_values_8903(src, n):
    assert len(POWERSHELL_RULES["closures"].findall(src)) == n


@pytest.mark.parametrize(
    "line",
    ["if ($x) { . ./lib.ps1 }", "$x = 1; . ./lib.ps1", "try { Import-Module ./lib.ps1 } catch {}"],
)
def test_powershell_dependency_capture_after_a_statement_or_brace_on_one_line(line):
    """#10715: the edge capture was anchored to the line start."""
    match = POWERSHELL_RULES["_dependency_capture"].search(line)
    assert match and "./lib.ps1" in match.groups()


@pytest.mark.parametrize("unit", ['"`', '`"', "'"])
def test_powershell_import_literal_spans_are_linear_on_unclosed_quotes(unit):
    """#10715: an unclosed quote is read once, not once again from every later quote."""
    spans = re.compile(LANGUAGE_DEFINITIONS["powershell"]["import_skip_literal_spans"])
    assert_scales_linearly(lambda n: list(spans.finditer(unit * n)), 20_000, 80_000)


@pytest.mark.parametrize(
    "line, named",
    [
        ("Import-Module -Name lib", {"lib"}),
        ("Import-Module -Force -Name:lib", {"lib"}),
        ("Import-Module -ErrorAction Stop lib", {"lib"}),
        ("ipmo lib", {"lib"}),
        ("ipmo -Name a, b", {"a", "b"}),
        ("ipmo $PSScriptRoot/lib.psm1", {"$PSScriptRoot/lib.psm1"}),
        ("Import-Module -ListAvailable", set()),
        ("ipmo @parameters", set()),
        ("Import-Module -Name (Join-Path $unknown 'lib.psm1')", set()),
    ],
)
def test_powershell_import_module_parameters_and_alias(line, named):
    """#10715: the module operand is read past `-Name`, other parameters and the `ipmo` alias."""
    definition = LANGUAGE_DEFINITIONS["powershell"]
    assert extract_raw_imports(definition["rules"]["_dependency_capture"], line, definition) == named


@pytest.mark.parametrize(
    "source, named",
    [
        ("#Requires -Modules lib", {"lib"}),
        ("  #requires -version 5.1 -module a, 'b c' -RunAsAdministrator", {"a", "b c"}),
        ("#Requires -Modules @{ModuleName='a'; ModuleVersion='1.0'}, .\\b.psd1\r\n", {"a", "./b.psd1"}),
        ("#Requires -RunAsAdministrator", set()),
        ("# #Requires -Modules lib", set()),
        ("Get-Thing #Requires -Modules lib", set()),
        ("<#\n#Requires -Modules lib\n#>", set()),
        ("@'\n#Requires -Modules lib\n'@", set()),
        ('$a = "x\n#Requires -Modules lib\n"', set()),
    ],
)
def test_powershell_requires_modules_directive(source, named):
    """#10715: `#Requires -Modules` is a directive only as the first item of a code line."""
    assert requires_directive_tokens(source) == named


@pytest.mark.parametrize("unit", ['"`', "'", "<#", '@"\n', "#Requires -Modules a,", "#Requires -Modules @{"])
def test_powershell_requires_scan_is_linear(unit):
    assert_scales_linearly(lambda n: requires_directive_tokens(unit * n), 4_000, 16_000)
