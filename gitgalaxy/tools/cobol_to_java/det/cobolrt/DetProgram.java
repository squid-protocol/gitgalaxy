package __PACKAGE__.cobolrt;

/**
 * The control flow every translated program shares: the PERFORM stack, the paragraph dispatcher's GO TO bit and
 * the exceptions that end a program (GOBACK / STOP RUN) or a PERFORM range. A port extends this and keeps only what
 * is its own: its storage, its paragraphs, and the switch that maps a paragraph number to its method.
 *
 * <p>This used to be pasted into every service (about 70 lines, identical in each); #8486 asks for such shims to
 * live in the runtime instead.
 */
public abstract class DetProgram {
    /** A paragraph method returns this bit with the paragraph number when it ended in a GO TO. */
    protected static final int GOTO = 1 << 20;

    /** The nested PERFORM depth at which a program stops with {@link PerformDepthExceeded}; set by a program that
     *  can PERFORM itself without end (C20: GnuCOBOL's stack check). */
    protected int performLimit = Integer.MAX_VALUE;

    /** The active PERFORMs' last paragraphs, outermost first. */
    private int[] performThru = new int[64];
    private int performDepth = 0;

    /** The number of paragraphs: control past the last one ends the program. A program with no dispatcher (the
     *  structured style, which never calls {@link #perform}) leaves this as it is. */
    protected int paragraphCount() {
        return 0;
    }

    /** Runs paragraph {@code i}: its number, with {@link #GOTO} set when it ended in a GO TO. */
    protected int run(int i) {
        throw new IllegalStateException("paragraph " + i);
    }

    /** Starts the program's PERFORM stack empty. */
    protected final void resetPerform() {
        performDepth = 0;
    }

    /** The structured style's PERFORM of a program that can recurse: counts one frame, as {@link #perform} does. */
    protected final void enterPerform() {
        if (++performDepth >= performLimit) {
            throw new PerformDepthExceeded();
        }
    }

    /** The counted PERFORM returned. An exception past it ends the run; the next entry starts with resetPerform. */
    protected final void exitPerform() {
        performDepth--;
    }

    /** GOBACK / STOP RUN. */
    protected static final class Goback extends RuntimeException {
        private static final long serialVersionUID = 1L;

        public Goback() {
            super(null, null, false, false);
        }
    }

    /** Control reached the end of an outer active PERFORM's range: that PERFORM returns ({@code depth}). */
    private static final class PerformExit extends RuntimeException {
        private static final long serialVersionUID = 1L;
        final int depth;

        PerformExit(int depth) {
            super(null, null, false, false);
            this.depth = depth;
        }
    }

    /** C20: a PERFORM nested past the depth GnuCOBOL's stack check allows (the run stops there). */
    protected static final class PerformDepthExceeded extends RuntimeException {
        private static final long serialVersionUID = 1L;

        public PerformDepthExceeded() {
            super("stack overflow, possible PERFORM depth exceeded", null, false, false);
        }
    }

    /**
     * PERFORM from THRU thru. When control falls off the end of a paragraph, the innermost active PERFORM whose
     * range ends there returns -- this one, or an outer one a GO TO reached the end of, abandoning the PERFORMs
     * inside it (GnuCOBOL, as IBM: test_det_programs.py, GOTOOUT).
     */
    protected final void perform(int from, int thru) {
        int mine = performDepth;
        if (mine == performThru.length) {
            performThru = java.util.Arrays.copyOf(performThru, mine * 2);
        }
        performThru[performDepth++] = thru;
        if (performDepth >= performLimit) {
            throw new PerformDepthExceeded();
        }
        try {
            int i = from;
            while (true) {
                int next = run(i);
                boolean jumped = (next & GOTO) != 0;
                next &= ~GOTO;
                if (!jumped) {
                    if (i == thru) {
                        return;
                    }
                    for (int d = mine - 1; d >= 0; d--) {
                        if (performThru[d] == i) {
                            throw new PerformExit(d);
                        }
                    }
                }
                if (next >= paragraphCount()) {
                    throw new Goback();
                }
                i = next;
            }
        } catch (PerformExit e) {
            if (e.depth != mine) {
                throw e;
            }
        } finally {
            performDepth = mine;
        }
    }
}
