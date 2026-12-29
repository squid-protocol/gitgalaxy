# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""#12170: the shell commands that Dockerfile `RUN` lines, makefile recipes and CI `run:` steps share.

Each constant is the command after its position; a language puts its own command position (`at_command`) in front.
The families follow shell.py's rules, so one command counts for the same family in every file that carries it.
"""

# What ends a command name: not `cat-foo`, `dd=1`, `cp:` or `rm.txt`.
END = r"(?![\w=.:/-])"

# After `; & | ( {` or a keyword that takes a command; a `\` line break may follow (`foo && \`). `$(` is no opener here.
_AFTER = (
    r"(?:(?:[;&|{!`]|(?<!\$)\(|\b(?:then|do|else|if|elif|while|until)\b(?=[ \t\\]))[ \t]*(?:\\\r?\n[ \t\r\n]{0,200})?)"
)
# The same without `$(` and the backtick, for `echo`: one that opens a capture is data flow, not console output (#9338).
_AFTER_NO_CAPTURE = r"(?:(?:[;&|{!]|(?<![$<>])\(|\b(?:then|do|else)\b(?=[ \t\\]))[ \t]*(?:\\\r?\n[ \t\r\n]{0,200})?)"
# `FOO=1 sudo -E /usr/bin/` before the command itself.
_PREFIX = (
    r"(?:[A-Za-z_]\w{0,60}=[^\s;&|()`]{0,200}[ \t]+){0,5}"
    r"(?:(?:sudo|exec|command|env|nohup|nice|time|xargs)[ \t]+(?:-\S{0,60}[ \t]+){0,4})?"
    r"(?:/?[\w.-]{1,40}/){0,6}"
)


def at_command(line_start: str, commands: str, capture: bool = True) -> str:
    """`commands` at a command position; `line_start` is the language's own opener of a command line."""
    after = _AFTER + r"|\$\([ \t]*" if capture else _AFTER_NO_CAPTURE
    return r"(?:" + line_start + r"|" + after + r")" + _PREFIX + r"(?:" + commands + r")"


# One word of a command line: an escape or `\` line break, a quoted string, a redirect that stays on the console, any other character.
_WORD = (
    r"(?:\\[\s\S]|\"(?:[^\"\\]|\\[\s\S]){0,500}+\"|'[^']{0,500}+'|2>&?|>>?[ \t]*(?:&|/dev/(?:null|std|fd|tty))"
    r"|[^\n;&|\"'\\>])"
)
# #9338: an `echo` piped on or written to a file is data flow, not a print.
_TO_FILE = _WORD + r"{0,600}+>>?[ \t]*[^\s&]"
NOT_DATA_FLOW = r"(?!" + _WORD + r"{0,600}+(?:\|(?!\|)|>>?[ \t]*[^\s&]))"
PRINTS = r"(?:echo|printf)[ \t]+(?=[^\s;&|)])" + NOT_DATA_FLOW + r"|(?:printenv|env)[ \t]*(?=$|;|&&)"

# io: commands whose job is to move file or network data (shell.py `io`), and an `echo` written to a file.
FILE_IO = (
    r"(?:cat|cp|mv|mkdir|touch|ln|tee|scp|rsync|nc|ncat|mktemp|curl|wget|dd|unzip|tar)"
    + END
    + r"|(?:psql|mysql|mysqldump|pg_dump|pg_restore|sqlite3|mongosh?|redis-cli)[ \t]+[-\w\"'$./]"
)
ECHO_TO_FILE = r"(?:echo|printf)" + END + r"(?=" + _TO_FILE + r")"
# A `<` or `>` to a real file (#9338): not `>&2`, `2>f`, /dev/std*, `<<EOF`, `$<` or `Jane <jane@x.org>`.
REDIRECT = (
    r"(?<![<>&2=\w$(%-])(?:>>?|<(?![^\s>]{1,80}[@>]))(?![<>&(=%])[ \t]*(?!/dev/(?:null|std|fd|tty)|\s)[^\s;&|)<>\\]"
)
# A package or source fetched from a registry or repository.
FETCHES = (
    r"\b(?:pip[0-9.]{0,4}[ \t]+install|(?:npm|pnpm)[ \t]+(?:ci|install|i|add)|yarn[ \t]+(?:install|add)"
    r"|(?:gem|bundle|composer|conda|mamba|cargo|poetry)[ \t]+install|go[ \t]+(?:get|mod[ \t]+download)|cargo[ \t]+fetch"
    r"|git[ \t]+(?:clone|fetch|pull|submodule[ \t]+update)|docker[ \t]+(?:pull|push))(?![\w-])"
)

# cleanup: removal of external state the program owns. `rm` on the root itself is high_risk_execution's (#2843, #2888).
RM_FORCED = r"\bxargs\b[^\n;&|]{0,60}?\brm[ \t]+-[a-zA-Z]{0,4}f|\brm[ \t]+-(?=[a-zA-Z]*f)[a-zA-Z]*+[ \t]+(?![\"']?/(?:[^A-Za-z]|$))\S"
REMOVES = (
    r"(?:rmdir|unlink|shred)[ \t]+[^\s;&|]"
    r"|find[ \t](?:[^\n;&|\\]|\\[\s\S]){1,400}?[ \t]-delete\b"
    r"|(?:go|cargo|dotnet|bazel)[ \t]+clean\b"
    r"|(?:mvnw?|gradlew?)[ \t](?:[^\n;&|]{0,80}?[ \t])?clean\b"
)
PACKAGE_CLEANUPS = (
    r"\b(?:apt(?:-get)?[ \t]+(?:-\S{1,40}[ \t]+){0,4}(?:clean|autoclean|autoremove|purge|remove)"
    r"|apk[ \t]+(?:-\S{1,40}[ \t]+){0,4}(?:del|(?:cache[ \t]+)?clean)"
    r"|(?:yum|dnf|microdnf)[ \t]+(?:-\S{1,40}[ \t]+){0,4}(?:clean|autoremove|remove|erase)"
    r"|pip[0-9.]{0,4}[ \t]+cache[ \t]+purge|(?:npm|yarn)[ \t]+cache[ \t]+clean|pnpm[ \t]+store[ \t]+prune"
    r"|(?:conda|mamba|micromamba)[ \t]+clean)(?![\w-])"
)
DOCKER_TEARDOWNS = (
    r"\bdocker(?:[ \t]+compose|-compose)?(?:[ \t]+-{1,2}[\w-]{1,30}(?:[ \t=]+[\w./$(){}-]{1,80})?){0,4}[ \t]+"
    r"(?:rmi?|stop|down|(?:system|volume|image|container|network|builder)[ \t]+(?:rm|prune))(?![\w-])"
)

# A handler installed for a signal: `trap - TERM` and `trap '' INT` install none.
_TRAP = r"trap[ \t]+(?!-|''|\"\")[^\n]{1,300}?\b"
TRAP_SAFETY = _TRAP + r"(?:ERR|EXIT|INT|TERM)\b"
TRAP_LISTENER = _TRAP + r"(?:ERR|EXIT|INT|TERM|HUP|QUIT|USR1|USR2)\b"
TRAP_EXIT = _TRAP + r"EXIT\b"

# safety: strict mode, a looked-up tool, a checksum or signature check. `$${X:-y}` is how a recipe spells it.
STRICT_MODE = r"\bset[ \t]+-(?:(?=[a-zA-Z]*[eu])[a-zA-Z]*+|o[ \t]+(?:pipefail|errexit|nounset))(?![\w-])"
CHECKS = (
    r"\bcommand[ \t]+-v\b|\b(?:sha(?:1|224|256|384|512)|md5|b2)sum[ \t]+(?:--?[\w-]{1,20}[ \t]+){0,3}?(?:-[a-z]{0,3}c|--check)\b"
    r"|\bgpg2?[ \t][^\n;&|]{0,120}?--verify\b"
)
FALLBACK = r"\$\{[A-Za-z_]\w{0,80}:[-=?](?:[^{}\n]|\{[^{}\n]{0,200}\}){0,300}\}"

# safety_bypasses: a certificate, signature or host-key check turned off, and a download piped to a shell.
UNCHECKED = (
    r"\b(?:curl|wget)[ \t]+[^|\n]{1,200}\|[ \t]*(?:sudo[ \t]+(?:-\S{1,20}[ \t]+){0,3})?(?:bash|sh|zsh)\b"
    r"|\bcurl[ \t](?:[^\n;&|]{0,200}?[ \t])?(?:-[a-zA-Z]{0,6}k[a-zA-Z]{0,6}|--insecure)(?![\w-])"
    r"|(?<![\w-])--(?:no-check-certificate|trusted-host|break-system-packages|nogpgcheck|no-gpg-checks?|allow-untrusted|allow-unauthenticated)(?![\w-])"
    r"|\bstrict-ssl[ \t=]+false\b|\bsslVerify[ \t=]+[\"']?(?:false|0)\b|\bStrictHostKeyChecking[ \t=]+no\b"
    r"|\bNODE_TLS_REJECT_UNAUTHORIZED[ \t]*[=:][ \t]*[\"']?0"
)

# high_risk_execution: program text handed to an interpreter (family (b)), privilege and whole-device commands (d, e).
RUNS_TEXT = (
    r"(?:ba|da|z|k)?sh[ \t]+(?:-[a-z]{1,6}[ \t]+){0,3}-[a-z]{0,5}c(?=[ \t])|python[0-9.]{0,5}[ \t]+-c(?=[ \t])"
    r"|(?:perl|ruby)[ \t]+(?:-\w{1,8}[ \t]+){0,3}-[a-z]{0,5}e(?=[ \t])|node[ \t]+(?:-e|--eval)(?=[ \t=])|php[ \t]+-r(?=[ \t])"
)
PRIVILEGED = r"chown[ \t]+(?:-R[ \t]+)?root\b|mkfs(?:\.\w{1,10})?[ \t]|dd[ \t]+(?:if|of|bs)="
# Owner ruling 2026-12-29 (#12170), over #2878 C4: a recursive delete is a site whatever its target (`rm -r build`, make's `$(RM) -r`), and
# so is setting a setuid or setgid bit (`chmod u+s`, `chmod 4755`, `install -m 2755`). `rm -f x`, `git rm -r` and `chmod g-s` are not.
_OPTIONS = r"(?:--?[\w-]{1,30}(?:=[^\s;&|]{1,80})?[ \t]+){0,4}?"
TREE_DELETE = (
    r"(?:(?<![\w.$-])(?<!git )(?<!svn )rm|\$[({]RM[)}])[ \t]+"
    + _OPTIONS
    + r"-(?:-recursive|(?=[a-zA-Z]{0,8}[rR])[a-zA-Z]{1,9})(?=[ \t]|\\?\r?\n)"
    r"|\baws[ \t]+s3[ \t]+rm[ \t][^\n;&|]{0,200}?[ \t]--recursive\b|\b(?:hdfs[ \t]+dfs|hadoop[ \t]+fs)[ \t]+-rm[ \t]+-[rR]\b"
)
_SETID_OCTAL = r"0?[2-7][0-7]{3}(?![\w.])"
_SETID_MODE = (
    r"[\"']?(?:"
    + _SETID_OCTAL
    + r"|(?:[ugoa]{0,4}[-+=][rwxXst]{0,6},){0,3}[uga]{0,4}[+=][rwxXt]{0,5}s[rwxXst]{0,5}(?!\w))"
)
SETID = (
    r"\bchmod[ \t]+"
    + _OPTIONS
    + _SETID_MODE
    + r"|\b(?:install|mkdir)[ \t](?:[^\n;&|]{0,160}?[ \t])?(?:-[a-zA-Z]{0,5}m[ \t]{0,4}|--mode[= ])"
    + _SETID_MODE
)
# `sudo` is a prefix elsewhere, so it is matched at its own position; an operand keeps a package list (`sudo \`) out.
SUDO = r"sudo[ \t]+[\w$./-]"
# ruling 2026-12-29 (#12170): a plain exit ends the script as STOP RUN does: high_risk_execution's, not a panic
EXIT = r"exit(?![\w=.:/-])"

# test: the framework's runner named as the command.
TEST_RUNNERS = (
    r"(?:(?:npx|bunx|pnpm|yarn|poetry[ \t]+run|bundle[ \t]+exec|npm[ \t]+exec|uv[ \t]+run)[ \t]+(?:--?[\w-]{1,30}[ \t]+){0,3})?"
    r"(?:jest|vitest|mocha|karma|rspec|phpunit|ctest|tox|nosetests|playwright[ \t]+test|cypress[ \t]+run"
    r"|python[0-9.]{0,5}[ \t]+-m[ \t]+unittest|(?:dotnet|mix|swift|deno|bun)[ \t]+test"
    r"|(?:mvnw?|gradlew?)[ \t](?:[^\n;&|]{0,80}?[ \t])?test)" + END
)
TEST_SCRIPTS = r"\b(?:npm|yarn|pnpm)[ \t]+(?:run[ \t]+)?test(?![\w-])|\b(?:pytest|(?:go|cargo|make)[ \t]+test)\b"

# concurrency: work started beside its caller.
PARALLEL = (
    r"\bxargs[ \t](?:[^\n;&|]{0,80}?[ \t])?(?:-[a-zA-Z0-9]{0,4}P[ \t]*[\d$]|--max-procs)"
    r"|(?:\bg?make|\$[({]MAKE[)}])[ \t](?:[^\n;&|]{0,80}?[ \t])?(?:-j|--jobs)(?![a-zA-Z])"
)
# `; & $dir\x.exe` is PowerShell's call operator, so a word must stand before the `&`.
BACKGROUND = r"(?<=[\w\"')}][ \t])&[ \t]+(?=[a-z./$(\"@])|(?<![&>|])&[ \t]*$"

# ipc_rpc_bridges: a client whose job is one call or one stream across a socket or bus.
IPC_CLIENTS = r"(?:grpcurl|grpc_cli|socat|nc|ncat|netcat|dbus-send|busctl|gdbus)[ \t]+[-\w\"'$./]"

# The lint and policy-scanner suppressions in a `#` comment, read from the raw text.
SUPPRESSIONS = (
    r"(?:checkov:skip=|(?:trivy|tfsec|kics-scan|zizmor)[: \t][ \t]*ignore|nosemgrep\b|shellcheck[ \t]+disable=)"
)
