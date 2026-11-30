package __PACKAGE__.cobolrt.le;

import __PACKAGE__.cobolrt.Field;
import java.util.ArrayList;
import java.util.List;
import java.util.function.Supplier;

/**
 * LE condition handling -- CEEHDLR, CEEHDLU and CEESGL (IBM z/OS Language Environment Programming Reference, "CEEHDLR
 * -- Register user-written condition handler", "CEEHDLU -- Unregister user-written condition handler", "CEESGL --
 * Signal a condition"; Programming Guide, "User-written condition handler interface"), the Java twin of the harness's
 * model tests/equivalence/le_conditions/ceecond.c (register L8). Written from IBM's manuals, ASSUMED, never z/OS-observed.
 *
 *   CALL "CEEHDLR" USING routine, token, fc      CALL "CEEHDLU" USING routine, fc      CALL "CEESGL" USING cond_rep, q_data, fc
 *
 * Handlers are queued per stack frame and driven last-registered first; a frame's queue goes when the frame leaves the
 * stack. CEEHDLR gives CEE000, or CEE080 (already registered for this frame; registered again) or CEE081 (a null
 * entry). CEEHDLU gives CEE000 or CEE07S (no such registration in this frame). CEESGL drives the signalling frame's
 * handlers, then each caller's frame: result_code is preset to 20 (percolate); 10 resumes after the CEESGL, 20 goes to
 * the next handler, 21 to the first handler of the frame before. Unhandled, a CEESGL with a feedback code of severity
 * 0 to 3 gives CEE069 and resumes; severity 0 and 1 without one are ignored.
 *
 * Refused by name (UnsupportedOperationException "... is not modelled", exit 98 in the oracle): no frame source; an
 * omitted fc on a service that does not succeed; result codes 30 / 31 / 32 / 60 and any other than 10 / 20 / 21; a
 * condition signalled, or a handler (un)registered, inside a handler; T_I_U (severity 4, or an unhandled 2 / 3 with no
 * fc); a case-1 token whose two severities differ; more than 64 registrations.
 *
 * A routine is a {@link Handler} (null: a null entry), a frame is any object, one per live activation, innermost first
 * ({@code frames}); an omitted fc or token is a null Field.
 */
public final class Ceecond {
    /** A user-written condition handler: handler(c_ctok, token, result_code, new_condition). */
    public interface Handler {
        void handle(byte[] cCtok, byte[] token, int[] resultCode, byte[] newCondition);
    }

    private static final int MAX = 64;

    private static final class Reg {
        Object frame;
        Handler fn;
        final byte[] token = new byte[4];
    }

    private final Supplier<Object[]> frames;
    private final List<Reg> regs = new ArrayList<>();
    private boolean dispatching;

    /** `frames`: the live activations, innermost (the caller of the service) first; null: no frame source, all refused. */
    public Ceecond(Supplier<Object[]> frames) {
        this.frames = frames;
    }

    private static UnsupportedOperationException refusal(String service, String what) {
        return new UnsupportedOperationException(service + ": " + what + " is not modelled");
    }

    /** A case-1 LE token (CEE000 is all zero): severity, message number, case 1 / severity / control 1, "CEE" in EBCDIC, ISI 0. */
    private static void putToken(Field fc, int sev, int msg) {
        byte[] b = fc.storage().bytes;
        int o = fc.offset();
        java.util.Arrays.fill(b, o, o + 12, (byte) 0);
        if (sev == 0 && msg == 0) {
            return;
        }
        b[o + 1] = (byte) sev;
        b[o + 2] = (byte) (msg >> 8);
        b[o + 3] = (byte) msg;
        b[o + 4] = (byte) (0x40 | (sev << 3) | 1);
        b[o + 5] = (byte) 0xC3;
        b[o + 6] = (byte) 0xC5;
        b[o + 7] = (byte) 0xC5;
    }

    private static void feedback(String service, Field fc, int sev, int msg) {
        if (fc != null) {
            putToken(fc, sev, msg);
        } else if (sev != 0 || msg != 0) {
            throw refusal(service, "signalling the service's own condition (an omitted fc)");
        }
    }

    /** The live chain; registrations of frames no longer on it are dropped (IBM: unregistered when the frame goes). */
    private Object[] live(String service) {
        if (frames == null) {
            throw refusal(service, "the caller's stack frame (no frame source for this runtime)");
        }
        Object[] chain = frames.get();
        if (chain.length < 1) {
            throw refusal(service, "a call with no stack frame");
        }
        regs.removeIf(r -> {
            for (Object f : chain) {
                if (f == r.frame) {
                    return false;
                }
            }
            return true;
        });
        return chain;
    }

    // [rule RT-LE-CONDITION-HANDLING]
    public void hdlr(Handler routine, Field token, Field fc) {
        if (dispatching) {
            throw refusal("CEEHDLR", "registering a handler inside a handler");
        }
        Object[] chain = live("CEEHDLR");
        if (routine == null) {
            feedback("CEEHDLR", fc, 3, 257); // CEE081
            return;
        }
        boolean again = false;
        for (Reg r : regs) {
            again |= r.frame == chain[0] && r.fn == routine;
        }
        if (regs.size() == MAX) {
            throw refusal("CEEHDLR", "more than 64 registered handlers");
        }
        Reg r = new Reg();
        r.frame = chain[0];
        r.fn = routine;
        if (token != null) {
            System.arraycopy(token.storage().bytes, token.offset(), r.token, 0, 4);
        }
        regs.add(r);
        feedback("CEEHDLR", fc, again ? 1 : 0, again ? 256 : 0); // CEE080 / CEE000
    }

    public void hdlu(Handler routine, Field fc) {
        if (dispatching) {
            throw refusal("CEEHDLU", "unregistering a handler inside a handler");
        }
        Object[] chain = live("CEEHDLU");
        for (int i = regs.size() - 1; i >= 0; i--) {
            if (regs.get(i).frame != chain[0] || regs.get(i).fn != routine) {
                continue;
            }
            regs.remove(i);
            feedback("CEEHDLU", fc, 0, 0);
            return;
        }
        feedback("CEEHDLU", fc, 1, 252); // CEE07S
    }

    public void sgl(Field cond, Field fc) {
        if (dispatching) {
            throw refusal("CEESGL", "a condition signalled inside a handler");
        }
        Object[] chain = live("CEESGL");
        if (cond == null) {
            throw refusal("CEESGL", "an omitted cond_rep");
        }
        byte[] c = new byte[12];
        System.arraycopy(cond.storage().bytes, cond.offset(), c, 0, 12);
        int sev = (c[4] >> 3) & 7;
        int kase = (c[4] & 0xFF) >> 6;
        if (kase == 1 && (((c[0] & 0xFF) << 8) | (c[1] & 0xFF)) != sev) {
            throw refusal("CEESGL", "a case-1 token whose two severities differ");
        }
        if (sev > 4) {
            throw refusal("CEESGL", "a severity above 4");
        }
        for (Object frame : chain) {
            for (int i = regs.size() - 1; i >= 0; i--) {
                if (regs.get(i).frame != frame) {
                    continue;
                }
                Reg r = regs.get(i);
                int[] result = {20}; // IBM: percolate when the handler sets no result_code
                dispatching = true;
                try {
                    r.fn.handle(c.clone(), r.token.clone(), result, new byte[12]);
                } finally {
                    dispatching = false;
                }
                if (result[0] == 10) { // resume at the resume cursor: after this CEESGL
                    feedback("CEESGL", fc, 0, 0);
                    return;
                }
                if (result[0] == 21) { // the first handler of the frame before
                    break;
                }
                if (result[0] != 20) {
                    throw refusal("CEESGL", "handler result_code " + result[0] + " (only 10, 20 and 21 are)");
                }
            }
        }
        if (fc != null && sev <= 3) {
            putToken(fc, 0, 201); // CEE069: an unhandled condition was returned in a feedback code
            return;
        }
        if (fc == null && sev <= 1) {
            return; // a safe condition, ignored
        }
        throw refusal("CEESGL", "an unhandled condition promoted to T_I_U (thread termination)");
    }
}
