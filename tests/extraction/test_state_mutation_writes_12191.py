"""#12191: the write forms `state_mutation` counts in five languages with no plain assignment statement of their own.

Each language has the forms that count (one hit each) and the neighbours that must stay uncounted.
"""

import pytest
from _timing import assert_cpu_below

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

COUNTED = {
    "assembly": [
        # read-modify-write, with and without `lock` and an AT&T size suffix
        "    xadd dword ptr [rdi], eax",
        "    lock xadd dword ptr [rdi], eax",
        "    lock cmpxchg qword ptr [rdi], rdx",
        "    lock cmpxchg16b [rdi]",
        "    lock incl (%rax)",
        "    lock; incl (%rax)",
        "    fstp qword ptr [rsp]",
        "    xchg eax, ebx",
        "next: inc ecx",
        # Intel / NASM / MASM memory destinations
        "    mov dword ptr [rdi], eax",
        "    add qword ptr [rbx + 8], rax",
        "    or dword ptr [rdi], 0x10",
        "    shl dword ptr [rdi], 1",
        "    bts qword ptr [rdi], rcx",
        "    mov byte [es:di], 0",
        "    mov [count], eax",
        "    mov table[ebx], al",
        "    mov dword ptr counter, 1",
        "    sete byte ptr [rax]",
        "    pop qword [rax]",
        "    lock add [rdi], eax",
        "    movdqu [rsi], xmm0",
        "    rep stosb",
        "    rep movsq",
        # AT&T memory destinations
        "    movl %eax, (%rbx)",
        "    movq $1, 8(%rsp)",
        "    addl %eax, counter(%rip)",
        "    movb %al, (%rdi,%rcx,4)",
        "    popq 16(%rax)",
        "    shll (%rdi)",
        # ARM / AArch64
        "    str r0, [r1]",
        "    strb w0, [x1, #4]",
        "    stp x29, x30, [sp, #-16]!",
        "    stlxr w2, x0, [x1]",
        "    stmfd sp!, {r4-r7, lr}",
        "    st1 {v0.4s}, [x0]",
        "    ldadd w0, w1, [x2]",
        # RISC-V / MIPS / PowerPC
        "    sw a0, 0(sp)",
        "    sd ra, 8(sp)",
        "    fsd fs0, 16(sp)",
        "    sc.w t0, a1, (a0)",
        "    amoadd.w t0, a1, (a0)",
        "    stw r3, 0(r1)",
    ],
    "m4": [
        "pushdef([A], [1])",
        "m4_append([A], [1])",
        "m4_copy_force([FALLBACK], [ACTIVE])",
        "m4_rename_force([OLD], [NEW])",
        "m4_set_remove([MODS], [legacy])",
        "AS_VAR_SET([flag], [yes])",
        'AS_VAR_APPEND([CPPFLAGS], [" -DNDEBUG"])',
        "AS_VAR_ARITH([n], [$n + 1])",
        "AS_VAR_COPY([a], [b])",
    ],
    "acs": [
        "SetActorProperty(tid, APROP_Health, 100);",
        "SetActorVelocity(0, 1.0, 0, 0, 0, 0);",
        'SetUserVariable(tid, "user_energy", 50);',
        'SetUserArray(tid, "user_slots", 0, 1);',
        "SetThingSpecial(tid, 80);",
        "setactorangle (0, 0.5);",
        "SetLineSpecial(7, 80);",
        "SetSectorDamage(7, 5);",
        "SetPlayerProperty(0, 1, PROP_FROZEN);",
        'SetAmmoCapacity("Clip", 400);',
        'GiveInventory("BlueCard", 1);',
        'GiveActorInventory(tid, "Clip", 10);',
    ],
    "agc_assembly": [
        "        ADS     CDUXCMD",
        "        STODL   DELV",
        "        STOVL   VN",
        "        SSP     QPRET",
        "        SXA,1   STORE1",
        "        INCR    MODE",
    ],
    "embedded_python": [
        "motor.duty_u16(32768)",
        "motor.duty(512)",
        "motor.duty_ns(1000)",
        "motor.freq(1000)",
        "adc.atten(ADC.ATTN_11DB)",
        "adc.width(ADC.WIDTH_12BIT)",
        "dac.write_u16(100)",
    ],
}

NOT_COUNTED = {
    "assembly": [
        "    mov eax, 1",
        "    mov eax, dword ptr [rdi]",
        "    add rax, [rbx]",
        "    lea rax, [rbx + 8]",
        "    cmp byte [rdi], 0",
        "    test dword ptr [rdi], 1",
        "    push qword [rax]",
        "    movl (%rbx), %eax",
        "    addl (%rax,%rbx,4), %ecx",
        "    cmpl %eax, (%rbx)",
        "    movl $(SIZE), %eax",
        "    ldr r0, [r1]",
        "    ldp x29, x30, [sp], #16",
        "    lw a0, 0(sp)",
        "    movsd xmm0, qword ptr [rax]",
        '    .include "mov.inc"',
        "    fld qword ptr [rsp]",
        '    incbin "data.bin"',
    ],
    "m4": [
        "popdef([A])",
        "m4_copy([A], [B])",
        "AS_VAR_SET_IF([flag], [echo])",
        "AS_VAR_IF([flag], [yes], [echo])",
    ],
    "acs": [
        "GetActorProperty(tid, APROP_Health);",
        'SetCVar("sv_fastmonsters", 1);',
        'SetUserCVar(0, "x", 1);',
        "SetGravity(800.0);",
        'TakeInventory("BlueCard", 1);',
        "ClearInventory();",
        "-5:SetActorProperty(3),",
        "function void SetActorTint(int color)",
        "SetHudSize(640, 480, 1);",
    ],
    "agc_assembly": [
        "        CA      CDUXCMD",
        "        MASK    BIT1",
        "        VLOAD   DELV",
    ],
    "embedded_python": [
        "motor.duty_u16()",
        "motor.freq( )",
        "if motor.duty() > 10:",
        "def freq(self, hz):",
        "adc.read_u16()",
    ],
}


def _hits(lang: str, code: str) -> int:
    return len(LANGUAGE_DEFINITIONS[lang]["rules"]["state_mutation"].findall(code))


@pytest.mark.parametrize("lang,code", [(lang, code) for lang, cases in COUNTED.items() for code in cases])
def test_write_counts_once(lang, code):
    assert _hits(lang, code) == 1


@pytest.mark.parametrize("lang,code", [(lang, code) for lang, cases in NOT_COUNTED.items() for code in cases])
def test_neighbour_is_not_a_write(lang, code):
    assert _hits(lang, code) == 0


@pytest.mark.parametrize("lang", sorted(COUNTED))
def test_long_lines_stay_fast(lang):
    heads = ["    mov ", "    movl ", "    add dword ", "    str ", "    sw ", "m4_set_", "SetActor", "x.duty("]
    tails = ["a" * 20000, "a, " * 7000, "(%" * 10000, "[" * 20000, " " * 20000]
    source = "\n".join(head + tail for head in heads for tail in tails)
    assert_cpu_below(lambda: _hits(lang, source), 2.0)
