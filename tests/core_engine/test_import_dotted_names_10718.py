"""#10718: in PowerShell and Objective-C a dot is part of a module's name, never a path separator. A name like
`System.Text`, `Az.Accounts` or `UIKit.UIView` names that whole module or nothing: the file named like its last
segment is a different thing."""

import pytest

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor


def _edges(lang, importer, token, *others):
    main = {"path": importer, "lang_id": lang, "functions": [], "raw_imports": [token]}
    files = [{"path": path, "lang_id": lang, "functions": [], "raw_imports": []} for path in others]
    return sorted(dst for src, dst in NetworkRiskSensor()._resolve_edges([main, *files]) if src == importer)


@pytest.mark.parametrize(
    ("lang", "importer", "token", "decoy"),
    [
        ("powershell", "main.ps1", "System.Text", "Text.psm1"),
        ("powershell", "main.ps1", "Az.Accounts", "modules/Accounts.psm1"),
        ("powershell", "main.ps1", "System.Windows.Forms", "Forms.psm1"),
        ("objective-c", "app/main.m", "UIKit.UIView", "app/UIView.h"),
        ("objective-c", "app/main.m", "CoreGraphics.CGGeometry.Rect", "lib/Rect.h"),
    ],
)
def test_the_last_segment_alone_names_no_module(lang, importer, token, decoy):
    assert _edges(lang, importer, token, decoy) == []


@pytest.mark.parametrize(
    ("lang", "importer", "token", "target"),
    [
        ("powershell", "main.ps1", "My.Tools", "My.Tools.psm1"),
        ("powershell", "main.ps1", "My.Tools", "modules/My.Tools/My.Tools.psd1"),
        ("powershell", "main.ps1", "lib.ps1", "lib.ps1"),
        ("powershell", "main.ps1", ".\\modules\\Helper", "modules/Helper.psm1"),
        ("objective-c", "app/main.m", "X.generated.h", "app/X.generated.h"),
        ("objective-c", "app/main.m", "UIView.h", "app/UIView.h"),
    ],
)
def test_a_whole_name_or_a_path_still_resolves(lang, importer, token, target):
    assert _edges(lang, importer, token, target) == [target]
