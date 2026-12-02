/*
 * ceencod.c -- LE's CEENCOD ("Construct a condition token") written from IBM's manuals, for the equivalence harness
 * (#8062, register L8). The twin of det/cobolrt/le/Ceencod.java: the same bytes, the same refusals. ASSUMED
 * (IBM-documented), never z/OS-observed. Pure: no stack frame is read, so unlike le_conditions/ceecond.c it needs no
 * frame source and lives here, linked into every batch, call and CICS program.
 *
 * IBM references (z/OS 2.5): Programming Reference SA38-0683-50, "CEENCOD--Construct a condition token";
 * Programming Guide SA38-0682-50, Figure 74 "Language Environment condition token".
 *
 *   CALL "CEENCOD" USING c_1 c_2 case severity control facility_id i_s_info token fc
 *     c_1, c_2, case, severity, control: INT2; facility_id: CHAR3; i_s_info: INT4; token, fc: FEEDBACK (12 bytes)
 *
 * A case-1 token: severity (halfword), message number (halfword), one byte of case B'01' / severity / control, the
 * facility id in EBCDIC (3 bytes), the ISI (fullword). The fc is CEE000 (all zero). GnuCOBOL hands a CALLed C routine
 * bare pointers, so the widths are IBM's documented ones and cannot be checked here (the Java twin refuses any other
 * width); an omitted (OMITTED, a null pointer) argument is refused as the Java twin refuses a null item.
 * Refused by name (exit 98, "CEENCOD: ... is not modelled"): an omitted argument, case 2 (class and cause codes), a
 * severity above 4, a case-1 c_1 that differs from the severity, a control other than 0 / 1, a message number above
 * 32767, a facility id that is not three letters or digits.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void refuse(const char *what) {
    fprintf(stderr, "CEENCOD: %s is not modelled\n", what);
    fflush(stdout);
    exit(98);
}

static int half(const unsigned char *p, const char *what) {
    char m[96];
    if (!p) {
        snprintf(m, sizeof m, "%s that is not a halfword binary item", what);
        refuse(m);
    }
    return (short)((p[0] << 8) | p[1]);
}

/* EBCDIC (code page 037) of an upper-case ASCII letter or digit; 0 for anything else. */
static unsigned char ebcdic(unsigned char c) {
    if (c >= 'a' && c <= 'z') c = (unsigned char)(c - 'a' + 'A');
    if (c >= '0' && c <= '9') return (unsigned char)(0xF0 + (c - '0'));
    if (c >= 'A' && c <= 'I') return (unsigned char)(0xC1 + (c - 'A'));
    if (c >= 'J' && c <= 'R') return (unsigned char)(0xD1 + (c - 'J'));
    if (c >= 'S' && c <= 'Z') return (unsigned char)(0xE2 + (c - 'S'));
    return 0;
}

int CEENCOD(unsigned char *c1, unsigned char *c2, unsigned char *kase, unsigned char *sev, unsigned char *control,
            unsigned char *facility, unsigned char *isi, unsigned char *token, unsigned char *fc) {
    int k = half(kase, "a case argument");
    int sv = half(sev, "a severity argument");
    int ctl = half(control, "a control argument");
    int m1 = half(c1, "c_1");
    int msg = half(c2, "c_2");
    if (!isi) refuse("an i_s_info argument that is not a fullword binary item");
    if (!token) refuse("an omitted or short condition token");
    if (k != 1) {
        char m[64];
        snprintf(m, sizeof m, "a case-%d token (only case 1 is)", k);
        refuse(m);
    }
    if (sv < 0 || sv > 4 || m1 != sv) refuse("a severity above 4, or a case-1 c_1 that differs from the severity");
    if (ctl != 0 && ctl != 1) refuse("a control other than 0 or 1");
    if (msg < 0) refuse("a message number outside 0 to 32767");
    if (!facility) refuse("a facility id that is not three characters");
    unsigned char fid[3];
    for (int i = 0; i < 3; i++) {
        fid[i] = ebcdic(facility[i]);
        if (!fid[i]) refuse("a facility id that is not three letters or digits");
    }
    token[0] = 0;
    token[1] = (unsigned char)sv;
    token[2] = (unsigned char)(msg >> 8);
    token[3] = (unsigned char)(msg & 0xff);
    token[4] = (unsigned char)(0x40 | (sv << 3) | ctl);
    memcpy(token + 5, fid, 3);
    memcpy(token + 8, isi, 4);
    if (fc) memset(fc, 0, 12);
    return 0;
}
