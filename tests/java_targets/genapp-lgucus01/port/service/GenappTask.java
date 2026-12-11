package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.dto.contract.LgstsqDfhcommarea;
import java.nio.charset.Charset;
import java.util.Map;
import java.util.function.Consumer;

/**
 * One GenApp program's CICS calls in one task: LINK, ABEND, RETURN, and the incident report every GenApp program
 * writes the same way (WRITE-ERROR-MESSAGE: a dated line, then the COMMAREA's first 90 bytes, both through LGSTSQ).
 */
final class GenappTask {

    static final String ERROR_LOG = "LGSTSQ";
    private static final int QUOTED = 90;
    private static final int LOG_AREA = 99;
    private static final long ABSTIME_DIGITS = 100_000_000L;

    private final CicsTask task;
    private final Charset cs;
    private final String program;
    private final CommareaBinding commarea;

    GenappTask(CicsTask task, Charset cs, String program, CommareaBinding commarea) {
        this.task = task;
        this.cs = cs;
        this.program = program;
        this.commarea = commarea;
    }

    /**
     * LINK to `target` with `area` (its first `length` bytes are the COMMAREA); `back` takes a DTO-only answer.
     * Whether it was NORMAL (the area then holds what the program left).
     */
    boolean link(String target, Object dto, int length, Storage area, Consumer<Storage> back) {
        String resp = task.link(target, dto, length, area.bytes);
        boolean normal = "NORMAL".equals(resp);
        if (normal && !task.linkAreaBack()) {
            back.accept(area);
        }
        if (task.ended()) {
            throw abended();
        }
        condition(DetCics.resp(resp));
        return normal;
    }

    /** A command's condition no RESP option caught: CICS's default action -- ignored, or an abend. */
    void condition(int resp) {
        if (resp != 0) {
            DetCics.resolveCondition(Map.of(), task, DetCics.condition(resp), Map.of(), this::abended);
        }
    }

    /** EXEC CICS ABEND: the program (and, unless a caller handles it, the task) ends. */
    TaskEnded abend(String abcode) {
        task.abend(abcode);
        return abended();
    }

    /** The program ends by an abend: a LINKed one leaves its COMMAREA to its caller as it stands. */
    private TaskEnded abended() {
        return DetCics.abended(task, commarea::toCaller, TaskEnded::new);
    }

    /** EXEC CICS RETURN (or GOBACK), unless the task already ended. */
    void returnToCaller() {
        if (!task.ended()) {
            commarea.toCaller();
            task.returnTransid(null, null);
        }
    }

    /**
     * WRITE-ERROR-MESSAGE: "MMDDYYYY HHMMSS PROGRAM" and `detail` to the error log, then (with a COMMAREA) its first
     * 90 bytes, "COMMAREA=" before them.
     */
    void reportIncident(String detail) {
        // GenApp keeps ABSTIME in a PIC S9(8) COMP item: TRUNC(STD) leaves its last eight digits, so every incident
        // is dated in January 1900 (as on z/OS; a Java-native log would take the clock as it is)
        long now = task.asktime() % ABSTIME_DIGITS;
        String date = fit(CicsTask.formatDate(now, "MMDDYYYY", ""), 8);
        String time = fit(CicsTask.formatTime(now, ""), 6);
        String line = date + " " + time + " " + fit(program, 8) + detail;
        logLink(line.getBytes(cs), line.length());
        int calen = commarea.calen();
        if (calen > 0) {
            byte[] msg = ("COMMAREA=" + " ".repeat(QUOTED)).getBytes(cs);
            byte[] quoted = DetCics.bytes(Field.alphanumeric(commarea.s, 0, Math.min(calen, QUOTED), false));
            System.arraycopy(quoted, 0, msg, 9, quoted.length);
            logLink(msg, msg.length);
        }
    }

    private void logLink(byte[] message, int length) {
        Storage area = new Storage(LOG_AREA);
        System.arraycopy(message, 0, area.bytes, 0, Math.min(message.length, LOG_AREA));
        LgstsqDfhcommarea dto = new LgstsqDfhcommarea();
        dto.setCommaData(Cobol.text(Field.alphanumeric(area, 0, QUOTED, false), cs));  // COMMA-DATA: LGSTSQ's first 90 bytes
        link(ERROR_LOG, dto, length, area, a -> { });
    }

    /** A number as GenApp's messages show it (PIC +9(5)): its sign, then its last five digits. */
    static String signed5(long v) {
        return (v < 0 ? "-" : "+") + String.format("%05d", Math.abs(v) % 100000);
    }

    static String fit(String s, int width) {
        return s.length() >= width ? s.substring(0, width) : s + " ".repeat(width - s.length());
    }
}
