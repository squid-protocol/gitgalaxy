"""#8486: the PERFORM machinery lives in cobolrt's DetProgram, not pasted into every service.

`DetProgram.perform` must behave exactly as the dispatcher text every det port used to carry. The reference below is
that old text (kept here as the specification); a Java harness runs random paragraph programs -- fall-through, GO TO,
PERFORM ranges, PERFORM then GO TO, GOBACK, a depth limit, runaway loops -- through both and compares the paragraph
trace and how each run ended. 200,000 programs agreed when the class was extracted; this keeps 30,000 as a guard.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
BASE = REPO / "gitgalaxy" / "tools" / "cobol_to_java" / "det" / "cobolrt" / "DetProgram.java"
JAVA_FLAGS = ["-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8"]

HARNESS = r"""
import gg.cobolrt.DetProgram;
import java.util.*;

public class Diff {
    // action kinds per paragraph
    static final int FALL = 0, GOTO_ = 1, PERFORM = 2, GOBACK = 3, PERFORM_THEN_GOTO = 4;

    static class Spec {
        int n; int[] kind, a, b;
        Spec(int n, Random r) {
            this.n = n; kind = new int[n]; a = new int[n]; b = new int[n];
            for (int i = 0; i < n; i++) {
                kind[i] = r.nextInt(5);
                a[i] = r.nextInt(n);
                b[i] = a[i] + r.nextInt(n - a[i]);
            }
        }
    }

    // ---- OLD: the dispatcher text the translator pasted into every service (from the base commit) ----
    static class Old {
        final Spec s; final List<String> trace = new ArrayList<>(); int steps = 0; final int limit;
        private static final int GOTO = 1 << 20;
        Old(Spec s, int limit) { this.s = s; this.limit = limit; }
        private int[] performThru = new int[64];
        private int performDepth = 0;
        private static final class PerformExit extends RuntimeException {
            final int depth;
            PerformExit(int depth) { super(null, null, false, false); this.depth = depth; }
        }
        private static final class Goback extends RuntimeException { Goback() { super(null, null, false, false); } }
        private static final class PerformDepthExceeded extends RuntimeException {
            PerformDepthExceeded() { super("x", null, false, false); }
        }
        void perform(int from, int thru) {
            int mine = performDepth;
            if (mine == performThru.length) performThru = Arrays.copyOf(performThru, mine * 2);
            performThru[performDepth++] = thru;
            if (performDepth >= limit) throw new PerformDepthExceeded();
            try {
                int i = from;
                while (true) {
                    int next = run(i);
                    boolean jumped = (next & GOTO) != 0;
                    next &= ~GOTO;
                    if (!jumped) {
                        if (i == thru) return;
                        for (int d = mine - 1; d >= 0; d--) if (performThru[d] == i) throw new PerformExit(d);
                    }
                    if (next >= s.n) throw new Goback();
                    i = next;
                }
            } catch (PerformExit e) {
                if (e.depth != mine) throw e;
            } finally { performDepth = mine; }
        }
        int run(int i) {
            trace.add("p" + i);
            if (++steps > 400) throw new IllegalStateException("steps");
            switch (s.kind[i]) {
                case FALL: return i + 1;
                case GOTO_: return s.a[i] | GOTO;
                case PERFORM: perform(s.a[i], s.b[i]); return i + 1;
                case GOBACK: throw new Goback();
                default: perform(s.a[i], s.b[i]); return s.b[i] | GOTO;
            }
        }
        String go() {
            performDepth = 0;
            try { perform(0, s.n - 1); return "end"; }
            catch (Goback g) { return "goback"; }
            catch (PerformDepthExceeded e) { return "depth"; }
            catch (RuntimeException e) { return e.getClass().getSimpleName() + ":" + e.getMessage(); }
        }
    }

    // ---- NEW: a subclass of the runtime's DetProgram ----
    static class New extends DetProgram {
        final Spec s; final List<String> trace = new ArrayList<>(); int steps = 0;
        New(Spec s, int limit) { this.s = s; performLimit = limit; }
        @Override protected int paragraphCount() { return s.n; }
        @Override protected int run(int i) {
            trace.add("p" + i);
            if (++steps > 400) throw new IllegalStateException("steps");
            switch (s.kind[i]) {
                case FALL: return i + 1;
                case GOTO_: return s.a[i] | GOTO;
                case PERFORM: perform(s.a[i], s.b[i]); return i + 1;
                case GOBACK: throw new Goback();
                default: perform(s.a[i], s.b[i]); return s.b[i] | GOTO;
            }
        }
        String go() {
            resetPerform();
            try { perform(0, s.n - 1); return "end"; }
            catch (Goback g) { return "goback"; }
            catch (PerformDepthExceeded e) { return "depth"; }
            catch (RuntimeException e) { return e.getClass().getSimpleName() + ":" + e.getMessage(); }
        }
    }

    public static void main(String[] args) {
        int cases = 30000, bad = 0; Map<String, Integer> outcomes = new TreeMap<>();
        for (int c = 0; c < cases; c++) {
            Random r = new Random(c);
            Spec s = new Spec(2 + r.nextInt(12), r);
            int limit = (c % 3 == 0) ? 8 : Integer.MAX_VALUE;   // some with a depth limit (C20)
            Old o = new Old(s, limit); New n = new New(s, limit);
            String ro = o.go(), rn = n.go();
            outcomes.merge(ro, 1, Integer::sum);
            if (!ro.equals(rn) || !o.trace.equals(n.trace)) {
                if (bad++ < 3) System.out.println("DIFF seed " + c + ": " + ro + " vs " + rn);
            }
        }
        System.out.println("cases " + cases + " differences " + bad + " outcomes " + outcomes);
    }
}

"""

pytestmark = pytest.mark.skipif(not (shutil.which("javac") and shutil.which("java")), reason="needs a JDK")


def test_det_program_performs_like_the_old_inline_dispatcher(tmp_path):
    pkg = tmp_path / "gg" / "cobolrt"
    pkg.mkdir(parents=True)
    (pkg / "DetProgram.java").write_text(
        BASE.read_text(encoding="utf-8").replace("__PACKAGE__", "gg"), encoding="utf-8"
    )
    (tmp_path / "Diff.java").write_text(HARNESS, encoding="utf-8")
    out = tmp_path / "out"
    c = subprocess.run(  # noqa: S603
        ["javac", "-encoding", "UTF-8", "-d", str(out), str(pkg / "DetProgram.java"), str(tmp_path / "Diff.java")],  # noqa: S607
        capture_output=True, text=True, encoding="utf-8", check=False,
    )  # fmt: skip
    assert c.returncode == 0, c.stderr
    r = subprocess.run(  # noqa: S603
        ["java", *JAVA_FLAGS, "-cp", str(out), "Diff"],  # noqa: S607
        capture_output=True, text=True, encoding="utf-8", check=False,
    )  # fmt: skip
    assert r.returncode == 0, r.stderr
    assert "differences 0 " in r.stdout, r.stdout
    # every way a run can end was exercised, or the agreement says little
    for ending in ("end=", "goback=", "depth=", "IllegalStateException:steps="):
        assert ending in r.stdout, r.stdout


def test_a_generated_service_extends_the_base_and_pastes_no_dispatcher():
    src = (REPO / "gitgalaxy" / "tools" / "cobol_to_java" / "det" / "program.py").read_text(encoding="utf-8")
    assert "extends DetProgram" in src
    for pasted in ("private void perform(int from, int thru)", "class PerformExit", "class Goback"):
        assert pasted not in src, f"a service would carry {pasted!r} again"
