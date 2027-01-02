"""high_risk_execution forms the contract names and the rules missed (#12189)."""

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

# language -> (one site each, lookalikes that are none)
CASES = {
    "shell": (
        ['source "$plugin_script"', ". $f", '. "${1}"', '[ -f "$f" ] && . "$f"', "eval source $v"],
        ['source "$DIR/x.sh"', ". $DIR/x.sh", 'source "${v:-x}"', "ls . $x", 'source "$v'],
    ),
    "hlasm": (
        [
            "         SYNCH (15)",
            "         SYNCHX (R15),RESTORE=YES",
            "         EXCP  MYIOB",
            "         SCHEDULE SRB=(R4),SCOPE=GLOBAL",
            "         IEAMSCHD EPADDR=MYSRB",
        ],
        ["EXCPVR   DS    0H", "         SCHEDULE ,X", "* EXCP MYIOB"],
    ),
    "objective-c": (
        [
            "[jsContext evaluateScript:scriptText];",
            "[[self web] evaluateJavaScript:js completionHandler:nil];",
            "    stringByEvaluatingJavaScriptFromString:js];",
            "[task launchAndReturnError:&launchError];",
        ],
        [
            "- (void)evaluateScript:(NSString *)s;",
            "- (void) evaluateScript:(NSString *)s;",
            "@selector(evaluateScript:)",
        ],
    ),
    "zig": (
        ["try std.fs.cwd().deleteTree(staging_dir);", "try dirs[i].deleteTree(p);"],
        ["pub fn deleteTree(self: Dir, sub_path: []const u8) !void {"],
    ),
}


def _hits(language, line):
    return len(list(LANGUAGE_DEFINITIONS[language]["rules"]["high_risk_execution"].finditer(line)))


@pytest.mark.parametrize(("language", "line"), [(k, x) for k, v in CASES.items() for x in v[0]])
def test_site_counts_once(language, line):
    assert _hits(language, line) == 1


@pytest.mark.parametrize(("language", "line"), [(k, x) for k, v in CASES.items() for x in v[1]])
def test_lookalike_does_not_count(language, line):
    assert _hits(language, line) == 0
