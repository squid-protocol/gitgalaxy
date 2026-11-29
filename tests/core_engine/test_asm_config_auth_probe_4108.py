# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# ==============================================================================
"""#4108: fixture probe of the last three thin signals no earlier slice covered.

Inline Assembly (`inline_asm`), System Configuration Changes (`system_config_mutation`) and Authentication &
Permission Checks (`auth_middleware`) fire on 6-12 crucible files each (`tests/signal_coverage_baseline.json`,
thin_coverage). Each is a per-language call/decorator list, so the probe plants one fire per family member in a
representative language, and near-miss controls that must stay at zero: a definition instead of a call, a mention
in a comment or string, a sibling name sharing a prefix. Pinned zeros (python's `inline_asm`, go's
`system_config_mutation`) record the languages whose rule is deliberately None.
"""

import pytest
from _timing import assert_cpu_below

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

FIRES = {
    "c_asm_volatile": ("c", "inline_asm", 'void f(void) { __asm__ volatile ("nop"); }\n'),
    "c_asm_block": ("c", "inline_asm", "void f(void) { __asm { mov eax, 1 } }\n"),
    "cpp_asm_goto": ("cpp", "inline_asm", 'void f() { asm goto ("jmp %l0" :::: out); }\n'),
    "rust_asm_macro": ("rust", "inline_asm", 'fn f() { unsafe { asm!("nop"); } }\n'),
    "rust_core_arch_asm": ("rust", "inline_asm", 'fn f() { unsafe { core::arch::asm!("nop"); } }\n'),
    "zig_asm_volatile": ("zig", "inline_asm", 'fn f() void { asm volatile ("nop"); }\n'),
    "solidity_assembly": ("solidity", "inline_asm", "contract C { function f() public { assembly { let x := 1 } } }\n"),
    "ada_machine_code": ("ada", "inline_asm", "with System.Machine_Code;\n"),
    "embedded_python_thumb": ("embedded_python", "inline_asm", "@micropython.asm_thumb\ndef f():\n    nop()\n"),
    "crystal_asm": ("crystal", "inline_asm", 'asm("nop")\n'),
    "elixir_put_env": ("elixir", "system_config_mutation", 'System.put_env("A", "b")\n'),
    "elixir_chmod": ("elixir", "system_config_mutation", 'File.chmod("/tmp/x", 0o600)\n'),
    "erlang_putenv": ("erlang", "system_config_mutation", 'os:putenv("A", "b"),\n'),
    "ocaml_chdir": ("ocaml", "system_config_mutation", 'let () = Unix.chdir "/tmp"\n'),
    "julia_env_write": ("julia", "system_config_mutation", 'ENV["A"] = "b"\n'),
    "r_sys_setenv": ("r", "system_config_mutation", 'Sys.setenv(A = "b")\n'),
    "r_setwd": ("r", "system_config_mutation", 'setwd("/tmp")\n'),
    "postgres_alter_system": ("postgresql", "system_config_mutation", "ALTER SYSTEM SET work_mem = '64MB';\n"),
    "fsharp_set_env": ("fsharp", "system_config_mutation", 'Environment.SetEnvironmentVariable("A", "b")\n'),
    "crystal_env_write": ("crystal", "system_config_mutation", 'ENV["A"] = "b"\n'),
    "python_login_required": ("python", "auth_middleware", "@login_required\ndef view(request):\n    pass\n"),
    "python_has_perm": ("python", "auth_middleware", "ok = user.has_perm('app.change')\n"),
    "python_check_password": ("python", "auth_middleware", "ok = check_password(pw, hashed)\n"),
    "js_passport": ("javascript", "auth_middleware", "app.use(passport.authenticate('jwt'));\n"),
    "js_jwt_verify": ("javascript", "auth_middleware", "const t = jwt.verify(token, key);\n"),
    "java_preauthorize": ("java", "auth_middleware", "@PreAuthorize(\"hasRole('A')\")\nclass C {}\n"),
    "csharp_authorize": ("csharp", "auth_middleware", "[Authorize]\npublic class C {}\n"),
    "go_bcrypt_compare": ("go", "auth_middleware", "err := bcrypt.CompareHashAndPassword(h, p)\n"),
    "php_gate_allows": ("php", "auth_middleware", "<?php\nif (Gate::allows('edit', $post)) {}\n"),
    "c_pam_authenticate": ("c", "auth_middleware", "int r = pam_authenticate(h, 0);\n"),
}

QUIET = {
    "c_asm_word_in_comment": ("c", "inline_asm", "// the asm keyword is not used here\nint x;\n"),
    "c_asm_identifier": ("c", "inline_asm", "int asmx = 1; int myasm = 2;\n"),
    "rust_asm_ident_no_bang": ("rust", "inline_asm", "fn f() { let asm = 1; }\n"),
    "solidity_assembly_word": ("solidity", "inline_asm", "// assembly is described elsewhere\ncontract C {}\n"),
    "python_has_no_inline_asm": ("python", "inline_asm", "asm('nop')\n"),
    "elixir_env_read": ("elixir", "system_config_mutation", 'System.get_env("A")\n'),
    "erlang_getenv": ("erlang", "system_config_mutation", 'os:getenv("A"),\n'),
    "ocaml_getenv": ("ocaml", "system_config_mutation", 'let v = Sys.getenv "A"\n'),
    "julia_env_read": ("julia", "system_config_mutation", 'x = ENV["A"]\n'),
    "julia_env_compare": ("julia", "system_config_mutation", 'if ENV["A"] == "b" end\n'),
    "r_getenv": ("r", "system_config_mutation", 'x <- Sys.getenv("A")\n'),
    "postgres_plain_select": ("postgresql", "system_config_mutation", "SELECT 1;\n"),
    "go_has_no_config_rule": ("go", "system_config_mutation", 'os.Setenv("A", "b")\n'),
    "python_def_authenticate": ("python", "auth_middleware", "def authenticate(self):\n    pass\n"),
    "python_login_in_string": ("python", "auth_middleware", "x = 'use @login_required here'\n"),
    "js_jwt_sign": ("javascript", "auth_middleware", "const t = jwt.sign(payload, key);\n"),
    "java_authorize_other": ("java", "auth_middleware", "@Authorized\nclass C {}\n"),
    "csharp_allow_anonymous": ("csharp", "auth_middleware", "[AllowAnonymous]\npublic class C {}\n"),
    "go_bcrypt_generate": ("go", "auth_middleware", "h, _ := bcrypt.GenerateFromPassword(p, 10)\n"),
}


def _count(lang, key, text):
    counts, *_ = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).coding_analysis([(lang, text, 0)])
    return counts[key]


@pytest.mark.parametrize("lang,key,text", list(FIRES.values()), ids=list(FIRES))
def test_member_fires(lang, key, text):
    assert _count(lang, key, text) >= 1, text


@pytest.mark.parametrize("lang,key,text", list(QUIET.values()), ids=list(QUIET))
def test_near_miss_stays_quiet(lang, key, text):
    assert _count(lang, key, text) == 0, text


def test_redos_immune():
    cases = (
        ("c", "inline_asm", "asm " + "volatile " * 3000 + "\n" + "__asm" + " " * 5000 + "\n"),
        ("r", "system_config_mutation", "Sys.setenv(" * 3000 + "\n" + "options" + " " * 5000 + "\n"),
        ("javascript", "auth_middleware", "passport.authenticate" + "(" * 3000 + "\n" + "req." * 3000 + "\n"),
    )
    for lang, key, src in cases:
        assert_cpu_below(lambda lang=lang, key=key, src=src: _count(lang, key, src), 5.0, what=f"{lang} {key} probe")
