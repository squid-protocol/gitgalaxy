"""
System Config Mutation (#4108 slice 13): thin-signal probe, kept as a regression guard.

The committed golden fixture fires `system_config_mutation` only for csd and jcl: language-crucible has no
crystal / fsharp / acs / zscript directory and its sql files hold no `ALTER SYSTEM`-shaped statement, so the other
live rules are a corpus gap, not broken detection. A rule regressing there would pass the golden check, so this pins
each live language end to end: a real scan of a planted file must put a count in `file_data.arch_sys_config`, and
a file with only look-alike text must put none.
"""

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from _timing import assert_scales_linearly  # noqa: E402

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

# language -> (file name, text that must fire, minimum count, text that must not fire)
LIVE = {
    "crystal": (
        "a.cr",
        'ENV["FOO"] = "x"\nDir.cd("/tmp")\nFile.chmod(0o644, "a")\n',
        3,
        'x = ENV["FOO"]\nputs x\n',
    ),
    "fsharp": (
        "a.fs",
        'open System\nlet f () =\n    Environment.SetEnvironmentVariable("A", "b")\n    Registry.SetValue("k", "n", "v")\n',
        2,
        'open System\nlet f () = Environment.GetEnvironmentVariable("A")\n',
    ),
    "postgresql": (
        "a.sql",
        "ALTER SYSTEM SET work_mem = 64;\nSELECT set_config('a', 'b', false);\nALTER ROLE bob SET search_path = x;\n",
        3,
        "SELECT current_setting('work_mem');\nCREATE FUNCTION f() RETURNS int AS $$ BEGIN RETURN 1; END $$ LANGUAGE plpgsql;\n",
    ),
    "acs": (
        "a.acs",
        'script 1 (void)\n{\n    SetCVar("x", 1);\n    ConsoleCommand("y");\n}\n',
        2,
        "script 1 (void)\n{\n    int a = GetCVar(1);\n}\n",
    ),
    "zscript": (
        "a.zs",
        'class A : Actor\n{\n    void Tick()\n    {\n        CVar c = CVar.GetCVar("x");\n        c.SetInt(1);\n        c.SetString("y");\n    }\n}\n',
        2,
        "class A : Actor\n{\n    void Tick()\n    {\n        int v = c.GetInt();\n    }\n}\n",
    ),
    "jcl": (
        "a.jcl",
        "//CSDJOB JOB 1\n//S1 EXEC PGM=DFHCSDUP\n//SYSIN DD *\n DEFINE TRANSACTION(ABCD) GROUP(G1)\n/*\n",
        1,
        "//J JOB 1\n//S1 EXEC PGM=IEFBR14\n",
    ),
    "csd": (
        "a.csd",
        "DEFINE TRANSACTION(ABCD) GROUP(G1)\n       PROGRAM(PROG1)\nDEFINE PROGRAM(PROG1) GROUP(G1)\n",
        2,
        "* a comment about DEFINE TRANSACTION\n",
    ),
    "cobol": (
        "a.cbl",
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. P1.\n       PROCEDURE DIVISION.\n           EXEC CICS SET FILE('F') CLOSED END-EXEC.\n           EXEC CICS SET\n               TDQUEUE('Q') DISABLED END-EXEC.\n           EXEC CICS CREATE PROGRAM('P') ATTRIBUTES(A) END-EXEC.\n           EXEC CICS DISCARD TRANSACTION('T') END-EXEC.\n           EXEC CICS CSD DEFINE FILE('F') GROUP('G') END-EXEC.\n           EXEC CICS CSD INSTALL GROUP('G') END-EXEC.\n           GOBACK.\n",
        6,
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. P1.\n       PROCEDURE DIVISION.\n           EXEC CICS SET TASK PRIORITY(1) END-EXEC.\n           EXEC CICS INQUIRE FILE('F') END-EXEC.\n           EXEC CICS DOCUMENT CREATE DOCTOKEN(T) END-EXEC.\n           EXEC CICS CSD INQUIREGROUP GROUP('G') END-EXEC.\n           DISPLAY 'EXEC CICS SET FILE(X) CLOSED'.\n      * EXEC CICS CREATE PROGRAM('P')\n           GOBACK.\n",
    ),
    "shell": (
        "a.sh",
        "#!/bin/sh\nsudo sysctl -w net.ipv4.ip_forward=1\nsysctl -p\nsysctl vm.swappiness=10\nsystemctl --now enable nginx\nsystemctl daemon-reload && systemctl mask foo\nupdate-rc.d ssh defaults\nchkconfig httpd on\nupdate-alternatives --set editor /usr/bin/vim\nhostnamectl set-hostname web1\ntimedatectl set-timezone UTC\ndefaults write com.apple.dock autohide -bool true\nfirewall-cmd --permanent --add-port=80/tcp\nsysctl -f /etc/s.conf\nsystemctl revert nginx\n",
        14,
        "#!/bin/sh\nsysctl net.ipv4.ip_forward\nsysctl -a\nsystemctl start nginx\nsystemctl restart nginx\nsystemctl is-enabled nginx\nsystemctl status nginx\nchkconfig --list\nupdate-alternatives --display editor\ndefaults read com.apple.dock\nfirewall-cmd --permanent --list-all\necho 'run systemctl enable nginx'\n# sysctl -w a=1\nenable_thing=1\n",
    ),
    "powershell": (
        "a.ps1",
        "New-Service -Name s -BinaryPathName x.exe\nSet-Service -Name s -StartupType Automatic\nSet-ItemProperty -Path 'HKLM:\\SOFTWARE\\A' -Name n -Value 1\nRemove-Item -Path HKCU:\\Software\\A\nreg add HKLM\\SOFTWARE\\A /v n /d 1\nsc.exe \\\\srv config s start= auto\nnetsh advfirewall set allprofiles state on\nsetx FOO bar /M\nNew-NetFirewallRule -DisplayName d\n[Environment]::SetEnvironmentVariable('A', 'b', 'Machine')\n[Microsoft.Win32.Registry]::SetValue('HKEY_CURRENT_USER\\A', 'n', 1)\nreg unload HKLM\\T\n",
        12,
        "Get-Service -Name s\nStart-Service s\nGet-ItemProperty -Path 'HKLM:\\SOFTWARE\\A'\nSet-ItemProperty -Path .\\a.txt -Name n -Value 1\nNew-Item -ItemType Directory -Path C:\\tmp\\x\nreg query HKLM\\SOFTWARE\nsc.exe query s\nsc out.txt 'x'\nnetsh wlan show profiles\n[Environment]::SetEnvironmentVariable('A', 'b', 'Process')\nWrite-Host 'New-Service is not run'\n# reg add HKLM\\A\nfunction Set-Service { }\n",
    ),
    "csharp": (
        "a.cs",
        "using System;\nusing Microsoft.Win32;\nclass A\n{\n    void F()\n    {\n"
        '        Registry.SetValue(@"HKEY_CURRENT_USER\\A", "n", 1);\n'
        '        Microsoft.Win32.Registry.LocalMachine.CreateSubKey(@"SOFTWARE\\A");\n'
        '        Registry.CurrentUser.DeleteSubKeyTree("A");\n'
        '        baseKey?.DeleteSubKey("B", false);\n'
        '        regKey.SetValue("n", "v");\n'
        '        _registryKey.DeleteValue("n");\n'
        '        key.SetValue("n", 5, RegistryValueKind.DWord);\n'
        '        Registry.LocalMachine.OpenSubKey("Run", true)?.DeleteValue("n", false);\n'
        '        Environment.SetEnvironmentVariable("A", Path.Combine(d, "x"),\n'
        "            EnvironmentVariableTarget.Machine);\n"
        "        serverManager.CommitChanges();\n"
        "        ManagedInstallerClass.InstallHelper(args);\n"
        "    }\n}\n",
        11,
        "using System;\nusing Microsoft.Win32;\nclass A\n{\n    void F()\n    {\n"
        '        var v = Registry.GetValue("HKEY_CURRENT_USER\\\\A", "n", null);\n'
        '        var k = Registry.LocalMachine.OpenSubKey("SOFTWARE");\n'
        "        property.SetValue(target, 1);\n"
        "        array.SetValue(1, 0);\n"
        "        monkey.SetValue(1);\n"
        "        cache.DeleteValue(1);\n"
        '        Environment.SetEnvironmentVariable("A", "b");\n'
        '        Environment.SetEnvironmentVariable("A", "b", EnvironmentVariableTarget.Process);\n'
        "        var t = EnvironmentVariableTarget.Machine;\n"
        "        transaction.CommitChanges();\n"
        '        service.Start();\n        Log("Registry.SetValue(x)");\n'
        '        // Registry.SetValue("k", "n", 1);\n'
        "    }\n    public RegistryKey CreateSubKey(string name) => null;\n}\n",
    ),
    "tcl": (
        "a.tcl",
        "package require registry\n"
        'registry set "HKEY_CURRENT_USER\\\\Software\\\\A" n v sz\n'
        "registry -64bit delete $key name\n"
        "if {$x} {registry set $key}\n"
        "catch { ::registry delete $key }\n"
        "proc f {k} {\n    set a 1; registry -32bit set $k n $a\n}\n",
        5,
        "registry get $key n\nregistry keys $key\nregistry values $key\nregistry type $key n\n"
        "registry broadcast Environment\nmyregistry set a b\n$registry set a b\nplugin registry set a b\n"
        'puts "registry set is not run"\n# registry delete $key\nregistry settings\n',
    ),
}


def _scan(tmp_path, files: dict) -> dict:
    src = tmp_path / "src"
    src.mkdir()
    for name, text in files.items():
        (src / name).write_text(text, encoding="utf-8")
    out = tmp_path / "out"
    env = dict(os.environ, GITGALAXY_LICENSE_KEY="COMMUNITY_FREE_TIER", GITGALAXY_DISABLE_GIT_HISTORY="1")
    subprocess.run(
        [sys.executable, "-m", "gitgalaxy.galaxyscope", str(src), "--db-only", "--output", str(out)],
        env=env,
        check=True,
        capture_output=True,
        timeout=120,
    )
    (db,) = out.glob("*_galaxy_master.db")
    con = sqlite3.connect(db)
    try:
        return {
            p: (lang, n) for p, lang, n in con.execute("select file_path, language, arch_sys_config from file_data")
        }
    finally:
        con.close()


@pytest.fixture(scope="module")
def scans(tmp_path_factory):
    fire = {name: text for name, text, _, _ in LIVE.values()}
    quiet = {"quiet_" + name: text for name, _, _, text in LIVE.values()}
    return _scan(tmp_path_factory.mktemp("fire"), fire), _scan(tmp_path_factory.mktemp("quiet"), quiet)


@pytest.mark.parametrize("language", sorted(LIVE))
def test_planted_mutation_fires_through_a_real_scan(scans, language):
    name, _, minimum, _ = LIVE[language]
    lang, count = scans[0][name]
    assert lang == language
    assert count == minimum


@pytest.mark.parametrize("language", sorted(LIVE))
def test_lookalike_text_does_not_fire(scans, language):
    name = "quiet_" + LIVE[language][0]
    lang, count = scans[1][name]
    assert lang == language
    assert count == 0


def test_mutation_text_inside_a_string_literal_does_not_fire(tmp_path):
    """Was a strict xfail (#2899 string-literal shape); crystal's literal shield (batch 2, 2026-11-30) closes it."""
    got = _scan(tmp_path, {"s.cr": 'puts "Dir.cd is not called"\n'})
    assert got["s.cr"][1] == 0


@pytest.mark.parametrize(
    ("language", "unit"),
    [
        ("csharp", ".OpenSubKey("),
        ("csharp", "Environment.SetEnvironmentVariable("),
        ("csharp", ".SetValue("),
        ("csharp", "Registry . LocalMachine ? . "),
        ("tcl", "registry -64bit "),
        ("tcl", "{ \t\t"),
    ],
)
def test_the_csharp_and_tcl_rules_scale_linearly(language, unit):
    rule = LANGUAGE_DEFINITIONS[language]["rules"]["system_config_mutation"]
    assert_scales_linearly(lambda n: rule.findall(unit * n), 4000, 32000, what=f"{language} {unit!r}")
