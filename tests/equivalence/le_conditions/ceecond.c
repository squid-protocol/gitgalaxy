/*
 * ceecond.c -- a model of Language Environment condition handling (CEEHDLR, CEEHDLU, CEESGL) written from IBM's
 * manuals, for the equivalence harness (#8062, register L8). GnuCOBOL has no LE runtime: this is the first slice of an
 * oracle a port's handler behaviour can be compared against. It is ASSUMED (IBM-documented), never z/OS-observed.
 *
 * Not yet linked into any program: tests/equivalence/le/ is linked into every batch, call and CICS program, this
 * directory is not. The GnuCOBOL frame source is ggframes.c (same directory); the harness link line is the next slice
 * (L8, "Remaining slices"). Until a frame source is installed every entry point that reads a frame refuses (exit 98), so a stray link
 * proves nothing.
 *
 * IBM references (z/OS 2.5):
 *   Programming Reference SA38-0683-50: "CEEHDLR--Register user-written condition handler", "CEEHDLU--Unregister
 *     user-written condition handler", "CEESGL--Signal a condition", "Invoking callable services" (fc), "ERRCOUNT".
 *   Programming Guide SA38-0682-50: "Handle cursor" / "Resume cursor", Table 34 "Default responses to unhandled
 *     conditions", "User-written condition handler interface" with Table 40 "Valid result codes", Figure 74
 *     "Language Environment condition token".
 *
 *   CALL "CEEHDLR" USING routine, token, fc      routine: a PROCEDURE-POINTER (its bytes hold the entry address)
 *   CALL "CEEHDLU" USING routine, fc
 *   CALL "CEESGL"  USING cond_rep, q_data_token, fc
 *   handler(c_ctok, token, result_code, new_condition)
 *   CALL "CEECMI"  USING cond_rep, insert_seq_num, insert_data, fc      (reads no frame; twin of Ceecond.cmi)
 *   CALL "CEEMGET" USING cond_token, message_area, msg_ptr, fc         (reads no frame; twin of Ceecond.mget)
 *   CALL "CEEMSG"  USING cond_token, message_file, fc                   (reads no frame; twin of Ceecond.msg)
 *
 * Modelled (IBM-documented):
 *   - handlers are queued per stack frame and driven LIFO; a frame's queue goes when the frame leaves the stack.
 *   - CEEHDLR: CEE000; CEE080 (sev 1, msg 256) when the routine is already registered for this frame, and it is
 *     registered again; CEE081 (sev 3, msg 257) for an entry that is not valid (here: a null entry, our reading).
 *   - CEEHDLU: CEE000; CEE07S (sev 1, msg 252) when the frame has no such registration.
 *   - CEESGL: the handlers of the signalling frame, then of each caller's frame; result_code preset to 20 (IBM: the
 *     default when a handler sets none); 10 resume at the resume cursor (after the CEESGL), 20 percolate to the next
 *     handler, 21 percolate to the first handler of the frame before; unhandled: with an fc and severity 0-3 the fc
 *     is CEE069 (sev 0, msg 201) and the program resumes after the call; without an fc, severity 0 or 1 is ignored.
 * Assumed (L8): the fc of a CEESGL whose condition a handler resumed is CEE000; COBOL's own handler between two
 *   frames percolates a condition CEESGL raised; the token bytes (case 1, control 1, facility "CEE" in EBCDIC, ISI
 *   zero, the L7 layout); ERRCOUNT is its default 0 (unlimited), so the error count never ends the enclave; of two
 *   registrations of one routine, CEEHDLU removes the later. The result_code is a 4-byte binary item in either byte
 *   order (GnuCOBOL holds BINARY / COMP big-endian, COMP-5 native), read as the smaller of its two readings.
 * Nested conditions (#11114, L8; Programming Guide, "Nested conditions"): a CEESGL inside a handler is handled by the queues
 *   from that handler's frame down, most recently registered first, and the handler that signalled goes on after it; the
 *   suspended condition's resume cursor is kept. Assumed: the depth limit is DEPTHCONDLMT's IBM-supplied default (10).
 * Registering inside a handler (#11114, L8; "recursion is allowed if a handler is registered within a handler"): the handler is an
 *   activation, so CEEHDLR / CEEHDLU there act on its own frame: a registration is live for nested conditions while the
 *   handler runs and goes with its frame; CEEHDLU finds only its own frame's registrations (CEE07S otherwise).
 * Resume cursor (#11114, L8): CEE3SRP gives a token for the point after the call (COBOL: SERVICE LABEL; a per-frame serial,
 *   freed with the frame); CEEMRCE, called from a handler, moves the resume cursor to it (CEE07V, sev 2 msg 255, for a
 *   token CEE3SRP never gave), and the handler's result 10 resumes there: gg_le_resume_point() names it. Assumed: the
 *   cursor is per CEESGL and survives percolation to a later handler. Refused by name: CEEMRCE outside a handler, a
 *   freed point (IBM: unpredictable), a point of an earlier frame (unwinding exit DSA routines), a moved cursor no handler
 *   resumed at, CEE3SRP inside a handler or with an omitted token, more than 64 live points.
 * Refused by name (exit 98, "... not modelled"): no frame source; an omitted fc on a service that does not succeed
 *   (IBM: the condition is then signalled); result code 60 (fix-up and resume) and any
 *   other value outside 10 / 20 / 21 / 30 / 31 / 32; more than 64 promote-and-restart responses in one CEESGL; more than 10 nested conditions; T_I_U (severity 4, or an
 *   unhandled severity 2 / 3 with no fc: the thread terminates); a case-1 token whose two severities disagree.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef int (*gg_le_handler)(unsigned char *, unsigned char *, unsigned char *, unsigned char *);
/* The stack frames live now, innermost (the caller of the service) first; each pointer names one activation. */
typedef int (*gg_le_frames_fn)(void **chain, int max);

#define GG_LE_MAX 64

static gg_le_frames_fn frames_fn;
static struct reg {
    void *frame;
    gg_le_handler fn;
    unsigned char token[8];
} regs[GG_LE_MAX];
static int nregs, dispatching; /* dispatching: the handlers running now (condition handling depth) */
/* Recovery points (CEE3SRP, #11114): the token is a serial that is never reused; a frame's points go with the frame. */
static struct point {
    void *frame;
    unsigned serial;
} points[GG_LE_MAX];
static int npoints;
static unsigned next_serial = 1, cursor, last_resume; /* cursor: the resume point CEEMRCE named (0: after the CEESGL) */

/* Called with 4 (c_ctok, token, result_code, new_condition) just before a handler is entered: a runtime whose entry
 * reached through a pointer reads its argument count from global state (GnuCOBOL's cob_call_params) sets it here. */
static void (*handler_hook)(int nparams);
/* CEEHDLR's token is 4 bytes, or a POINTER: a runtime that knows the size of the item it was passed says so (GnuCOBOL's
 * pointer is 8 bytes). NULL: 4. */
static int (*token_size_hook)(void);
void gg_le_set_token_size_hook(int (*hook)(void)) { token_size_hook = hook; }

void gg_le_set_frames(gg_le_frames_fn fn) { frames_fn = fn; nregs = 0; dispatching = 0; npoints = 0; cursor = 0; last_resume = 0; }
/* The recovery point the last CEESGL resumed at: a CEE3SRP token's serial, or 0 for after the CEESGL. */
unsigned gg_le_resume_point(void) { return last_resume; }
void gg_le_set_handler_hook(void (*hook)(int nparams)) { handler_hook = hook; }

static void refuse(const char *service, const char *what) {
    fprintf(stderr, "%s: %s is not modelled\n", service, what);
    fflush(stdout);
    exit(98);
}

/* A case-1 LE token (CEE000 is all zero): severity, message number, case 1 / severity / control 1, facility CEE (EBCDIC), ISI 0. */
static void token(unsigned char *fc, int sev, int msg) {
    static const unsigned char cee[3] = {0xC3, 0xC5, 0xC5};
    memset(fc, 0, 12);
    if (!sev && !msg) return; /* CEE000: all zero (as CEELOCT, L7) */
    fc[1] = (unsigned char)sev;
    fc[2] = (unsigned char)(msg >> 8);
    fc[3] = (unsigned char)(msg & 0xff);
    fc[4] = (unsigned char)(0x40 | (sev << 3) | 1);
    memcpy(fc + 5, cee, 3);
}

/* The handler's result_code item as a number. BINARY is big-endian under GnuCOBOL and COMP-5 the native int, and every
 * code of IBM's Table 40 is small, so the smaller of the two readings is the one the handler wrote (L8). */
static int handler_result(const unsigned char *rc) {
    unsigned v;
    memcpy(&v, rc, 4);
    unsigned swapped = (v >> 24) | ((v >> 8) & 0xff00u) | ((v << 8) & 0xff0000u) | (v << 24);
    return (int)(swapped < v ? swapped : v);
}

/* Write the outcome, or refuse when it is not CEE000 and the fc was omitted (IBM: the condition would be signalled). */
static void feedback(const char *service, unsigned char *fc, int sev, int msg) {
    if (fc) token(fc, sev, msg);
    else if (sev || msg) refuse(service, "signalling the service's own condition (an omitted fc)");
}

/* The live chain; registrations of frames no longer on it are dropped (IBM: unregistered when the frame goes). */
static int live(const char *service, void **chain) {
    if (!frames_fn) refuse(service, "the caller's stack frame (no frame source for this runtime)");
    int n = frames_fn(chain, GG_LE_MAX);
    if (n < 1) refuse(service, "a call with no stack frame");
    int kept = 0;
    for (int i = 0; i < nregs; i++) {
        int on = 0;
        for (int j = 0; j < n && !on; j++) on = regs[i].frame == chain[j];
        if (on) regs[kept++] = regs[i];
    }
    nregs = kept;
    kept = 0;
    for (int i = 0; i < npoints; i++) {
        int on = 0;
        for (int j = 0; j < n && !on; j++) on = points[i].frame == chain[j];
        if (on) points[kept++] = points[i];
    }
    npoints = kept;
    return n;
}

int CEEHDLR(unsigned char *routine, unsigned char *tok, unsigned char *fc) {
    void *chain[GG_LE_MAX];
    live("CEEHDLR", chain);
    gg_le_handler fn = NULL;
    if (routine) memcpy(&fn, routine, sizeof fn);
    if (!fn) {
        feedback("CEEHDLR", fc, 3, 257); /* CEE081 */
        return 0;
    }
    int again = 0;
    for (int i = 0; i < nregs; i++) again |= regs[i].frame == chain[0] && regs[i].fn == fn;
    if (nregs == GG_LE_MAX) refuse("CEEHDLR", "more than 64 registered handlers");
    regs[nregs].frame = chain[0];
    regs[nregs].fn = fn;
    memset(regs[nregs].token, 0, sizeof regs[nregs].token);
    int width = token_size_hook ? token_size_hook() : 4;
    if (width < 0 || width > (int)sizeof regs[nregs].token) width = sizeof regs[nregs].token;
    if (tok) memcpy(regs[nregs].token, tok, (size_t)width);
    nregs++;
    feedback("CEEHDLR", fc, again ? 1 : 0, again ? 256 : 0); /* CEE080 / CEE000 */
    return 0;
}

int CEEHDLU(unsigned char *routine, unsigned char *fc) {
    void *chain[GG_LE_MAX];
    live("CEEHDLU", chain);
    gg_le_handler fn = NULL;
    if (routine) memcpy(&fn, routine, sizeof fn);
    for (int i = nregs - 1; i >= 0; i--) {
        if (regs[i].frame != chain[0] || regs[i].fn != fn) continue;
        memmove(regs + i, regs + i + 1, (size_t)(nregs - i - 1) * sizeof regs[0]);
        nregs--;
        feedback("CEEHDLU", fc, 0, 0);
        return 0;
    }
    feedback("CEEHDLU", fc, 1, 252); /* CEE07S */
    return 0;
}

/* A promote response's new_condition (Programming Guide, "User-written condition handler interface"): IBM calls a promote
 * without a new condition token invalid, and a promotion to an IBM (PL/I) condition. Both are refused by name, as is a
 * token the model cannot read (the checks CEESGL makes of its own cond_rep). */
static void check_promoted(const unsigned char *c) {
    static const unsigned char ibm[3] = {0xC9, 0xC2, 0xD4};
    int zero = 1;
    for (int k = 0; k < 12; k++) zero &= c[k] == 0;
    if (zero) refuse("CEESGL", "a promote with no new condition token (IBM: invalid)");
    if (memcmp(c + 5, ibm, 3) == 0) refuse("CEESGL", "promoting to an IBM (PL/I) condition (IBM: invalid)");
    int sev = (c[4] >> 3) & 7;
    if ((c[4] >> 6) == 1 && ((c[0] << 8) | c[1]) != sev) refuse("CEESGL", "a promoted case-1 token whose two severities differ");
    if (sev > 4) refuse("CEESGL", "a promoted condition of severity above 4");
}

/* A condition signalled inside a handler is a nested condition (Programming Guide, "Nested conditions"): handling of the
 * original is suspended, the most recently raised one is handled by the queues from the handler's frame down, and the
 * handler that signalled goes on when it is handled. DEPTHCONDLMT is its IBM-supplied default, 10 (the initial condition
 * plus nine nested): one more abends, which is refused. */
#define GG_LE_DEPTHCONDLMT 10
static int sgl_body(unsigned char *cond, unsigned char *fc, int nested);
int CEESGL(unsigned char *cond, unsigned char *qdata, unsigned char *fc) {
    (void)qdata; /* placed in the ISI for CEEGQDT, which is not modelled */
    int nested = dispatching;
    if (nested >= GG_LE_DEPTHCONDLMT) refuse("CEESGL", "more than 10 nested conditions (DEPTHCONDLMT, IBM default 10)");
    unsigned scursor = cursor, slast = last_resume; /* the suspended condition's resume cursor is not the nested one's */
    int r = sgl_body(cond, fc, nested);
    if (nested) { cursor = scursor; last_resume = slast; }
    return r;
}

static int sgl_body(unsigned char *cond, unsigned char *fc, int nested) {
    void *chain[GG_LE_MAX];
    int n = live("CEESGL", chain);
    last_resume = cursor = 0;
    if (!cond) refuse("CEESGL", "an omitted cond_rep");
    int sev = (cond[4] >> 3) & 7, kase = cond[4] >> 6;
    if (kase == 1 && ((cond[0] << 8) | cond[1]) != sev) refuse("CEESGL", "a case-1 token whose two severities differ");
    if (sev > 4) refuse("CEESGL", "a severity above 4");
    unsigned char cur[12]; /* the condition the handlers are given: cond, then what a handler promoted it to */
    int restarts = 0;
    memcpy(cur, cond, 12);
    for (int f = 0; f < n; f++) {
        int again;
        do {
            again = 0;
            for (int i = nregs - 1; i >= 0; i--) {
                if (i >= nregs || regs[i].frame != chain[f]) continue; /* a handler may have changed the queue (only above i) */
                unsigned char ctok[12], tok[8], newc[12], rc[4];
                int result = 20; /* IBM: percolate when the handler sets no result_code */
                memcpy(ctok, cur, 12);
                memcpy(tok, regs[i].token, sizeof tok);
                memset(newc, 0, sizeof newc);
                memcpy(rc, &result, 4);
                dispatching++;
                if (handler_hook) handler_hook(4);
                regs[i].fn(ctok, tok, rc, newc);
                dispatching--;
                result = handler_result(rc);
                if (result == 10) { /* resume at the resume cursor: after this CEESGL, or where CEEMRCE moved it */
                    if (nested && cursor) refuse("CEESGL", "a nested condition resumed at a moved resume cursor");
                    if (cursor) {
                        int here = 0;
                        for (int k = 0; k < npoints; k++) here |= points[k].serial == cursor && points[k].frame == chain[0];
                        if (!here) refuse("CEESGL", "resuming at a recovery point of an earlier stack frame");
                    }
                    last_resume = cursor;
                    feedback("CEESGL", fc, 0, 0);
                    return 0;
                }
                if (result == 21) break; /* the first handler of the frame before */
                if (result >= 30 && result <= 32) { /* promote: 30 the next handler, 31 the frame before, 32 restart this frame */
                    check_promoted(newc);
                    memcpy(cur, newc, 12);
                    sev = (cur[4] >> 3) & 7;
                    if (result == 31) break;
                    if (result == 32) {
                        if (++restarts > GG_LE_MAX) refuse("CEESGL", "more than 64 promote-and-restart responses");
                        again = 1;
                        break;
                    }
                    continue;
                }
                if (result == 60) /* Table 40: only for a condition that allows it (Table 41: a math routine or arithmetic exception) */
                    refuse("CEESGL", "handler result_code 60 (fix-up and resume: no condition this model raises allows it)");
                if (result != 20) {
                    char what[96];
                    snprintf(what, sizeof what, "handler result_code %d (only 10, 20, 21, 30, 31 and 32 are)", result);
                    refuse("CEESGL", what);
                }
            }
        } while (again);
    }
    if (cursor) refuse("CEESGL", "a moved resume cursor that no handler resumed at");
    if (fc && sev <= 3) {
        token(fc, 0, 201); /* CEE069: an unhandled condition was returned in a feedback code */
        return 0;
    }
    if (!fc && sev <= 1) return 0; /* a safe condition, ignored */
    refuse("CEESGL", "an unhandled condition promoted to T_I_U (thread termination)");
    return 0;
}

/* CEE3SRP (Programming Reference, "CEE3SRP--Set resume point"): resume_token is an INT4 output naming the point after
 * the call (the COBOL SERVICE LABEL); here a serial in 4 big-endian bytes. CEE390 (stack frame not found) cannot arise:
 * the frame source always names the caller. */
int CEE3SRP(unsigned char *resume_token, unsigned char *fc) {
    void *chain[GG_LE_MAX];
    if (dispatching) refuse("CEE3SRP", "setting a resume point inside a handler");
    live("CEE3SRP", chain);
    if (!resume_token) refuse("CEE3SRP", "an omitted resume_token");
    if (npoints == GG_LE_MAX) refuse("CEE3SRP", "more than 64 live resume points");
    points[npoints].frame = chain[0];
    points[npoints].serial = next_serial;
    npoints++;
    for (int k = 0; k < 4; k++) resume_token[k] = (unsigned char)(next_serial >> (8 * (3 - k)));
    next_serial++;
    feedback("CEE3SRP", fc, 0, 0);
    return 0;
}

/* CEEMRCE (Programming Reference, "CEEMRCE--Move resume cursor explicit"): from a user condition handler, move the
 * resume cursor to the point CEE3SRP set; the handler's result_code 10 then resumes there. A token no CEE3SRP gave is
 * CEE07V (severity 2, message 255). */
int CEEMRCE(unsigned char *resume_token, unsigned char *fc) {
    void *chain[GG_LE_MAX];
    live("CEEMRCE", chain);
    if (!dispatching) refuse("CEEMRCE", "a call outside a condition handler");
    if (!resume_token) refuse("CEEMRCE", "an omitted resume_token");
    unsigned serial = 0;
    for (int k = 0; k < 4; k++) serial = (serial << 8) | resume_token[k];
    for (int k = 0; k < npoints; k++) {
        if (points[k].serial != serial) continue;
        cursor = serial;
        feedback("CEEMRCE", fc, 0, 0);
        return 0;
    }
    if (serial >= 1 && serial < next_serial) refuse("CEEMRCE", "a resume point whose stack frame has returned (IBM: unpredictable)");
    feedback("CEEMRCE", fc, 2, 255); /* CEE07V */
    return 0;
}

/* CEECMI (IBM: "CEECMI--Store and load message insert data"; #11114, register L8): give a case-1 token whose I_S_info
 * is zero an instance id (a serial, never a z/OS address); a token holding an id issued here keeps it. The insert data
 * is checked and not kept (CEEMGET and CEEMSG write a stand-in). The item widths are the translator's to
 * check: C sees only addresses. */
int CEECMI(unsigned char *cond, unsigned char *seq, unsigned char *data, unsigned char *fc) {
    static unsigned long issued;
    if (!cond) refuse("CEECMI", "an omitted or short condition token");
    if (!seq) refuse("CEECMI", "a sequence number that is not a fullword binary item");
    if (!data) refuse("CEECMI", "omitted or short insert data");
    if ((cond[4] & 0xC0) != 0x40) refuse("CEECMI", "a token that is not a case-1 condition token");
    unsigned long isi = ((unsigned long)cond[8] << 24) | ((unsigned long)cond[9] << 16)
                        | ((unsigned long)cond[10] << 8) | cond[11];
    if (isi > issued) refuse("CEECMI", "an instance information id this run did not issue");
    if ((seq[0] & 0x80) || !(seq[0] | seq[1] | seq[2] | seq[3])) refuse("CEECMI", "an insert sequence number below 1");
    int length = (data[0] << 8) | data[1]; /* a negative halfword reads above 254 */
    if (length > 254) refuse("CEECMI", "insert data below 0 or above 254 bytes");
    if (!isi) {
        issued++;
        for (int i = 0; i < 4; i++) cond[8 + i] = (unsigned char)(issued >> (24 - 8 * i));
    }
    if (fc) token(fc, 0, 0);
    return 0;
}

/* The stand-in message of a case-1 token, shared by CEEMGET and CEEMSG: facility ID, four-digit message number, severity
 * letter, then our own words (IBM's text is not shipped). Refuses by name, for `svc`, what Ceecond.standIn refuses. */
static int standin(const char *svc, const unsigned char *cond, char *text, size_t size) {
    if ((cond[4] & 0xC0) != 0x40) refuse(svc, "a token that is not a case-1 condition token");
    int sev = (cond[4] >> 3) & 7;
    if (((cond[0] << 8) | cond[1]) != sev) refuse(svc, "a case-1 token whose two severities differ");
    if (sev > 4) refuse(svc, "a severity above 4");
    int number = (cond[2] << 8) | cond[3];
    if (number > 9999) refuse(svc, "a message number above 9999");
    char facility[4] = {0};
    for (int i = 0; i < 3; i++) {
        unsigned b = cond[5 + i];
        if (b >= 0xC1 && b <= 0xC9) facility[i] = (char)('A' + b - 0xC1);
        else if (b >= 0xD1 && b <= 0xD9) facility[i] = (char)('J' + b - 0xD1);
        else if (b >= 0xE2 && b <= 0xE9) facility[i] = (char)('S' + b - 0xE2);
        else if (b >= 0xF0 && b <= 0xF9) facility[i] = (char)('0' + b - 0xF0);
        else refuse(svc, "a facility ID that is not letters and digits");
    }
    return snprintf(text, size, "%s%04d%c Stand-in: IBM message text is not modelled.", facility, number, "IWESC"[sev]);
}

/* CEEMGET (IBM: "CEEMGET--Get a message"; #11114, register L8): message_area is 80 characters, msg_ptr a 4-byte binary
 * integer, zero on the first call and returned zero. IBM's message text is not shipped: the stand-in is the token's
 * facility ID, four-digit message number and severity letter, then our own words; it always fits, so fc is CEE000. The
 * item widths are the translator's and the Java runtime's to check. */
int CEEMGET(unsigned char *cond, unsigned char *area, unsigned char *ptr, unsigned char *fc) {
    if (!cond) refuse("CEEMGET", "an omitted or short condition token");
    if (!area) refuse("CEEMGET", "a message area that is not 80 characters");
    if (!ptr) refuse("CEEMGET", "a msg_ptr that is not a fullword binary item");
    char text[81];
    int n = standin("CEEMGET", cond, text, sizeof text);
    if (ptr[0] | ptr[1] | ptr[2] | ptr[3]) refuse("CEEMGET", "a msg_ptr that is not zero (a later segment of a message)");
    memset(area, ' ', 80);
    memcpy(area, text, (size_t)n);
    if (fc) token(fc, 0, 0);
    return 0;
}

/* CEEMSG (IBM: "CEEMSG--Get, format, and dispatch a message"; #11114, register L8): message_file is a 4-byte binary
 * integer, 2 the default message file (here stdout). The line is the CEEMGET stand-in and a newline; fc is CEE000. */
int CEEMSG(unsigned char *cond, unsigned char *file, unsigned char *fc) {
    if (!cond) refuse("CEEMSG", "an omitted or short condition token");
    if (!file) refuse("CEEMSG", "a message_file that is not a fullword binary item");
    char text[81];
    standin("CEEMSG", cond, text, sizeof text);
    if (((unsigned)file[0] << 24 | file[1] << 16 | file[2] << 8 | file[3]) != 2u)
        refuse("CEEMSG", "a message_file other than 2 (the default message file)");
    printf("%s\n", text);
    fflush(stdout);
    if (fc) token(fc, 0, 0);
    return 0;
}
