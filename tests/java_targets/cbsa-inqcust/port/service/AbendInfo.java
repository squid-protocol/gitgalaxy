package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Figurative;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.dto.contract.AbndprocDfhcommarea;
import java.math.BigDecimal;
import java.nio.charset.Charset;

/**
 * CBSA's abend record (copybook ABNDINFO, 681 bytes): what a program tells ABNDPROC before it abends, which ABNDPROC
 * writes to the ABNDFILE log. Built in the record's own byte layout, since ABNDPROC and the log read it so.
 */
final class AbendInfo {

    static final int LENGTH = 681;

    private final Charset cs;
    final Storage s = new Storage(LENGTH);
    private final Field utime;
    private final Field taskNumber;
    private final Field resp;
    private final Field resp2;

    /**
     * An incident of `program`, task `task`: its response codes, abend code and message. `message` gets the record's
     * own response-code text (sign and eight digits), as the program's STRING read it.
     */
    AbendInfo(CicsTask task, Charset cs, Field eibTaskNumber, int eibResp, int eibResp2, String abcode, String program,
              java.util.function.BiFunction<String, String, String> message) {  // fmt: skip
        this.cs = cs;
        utime = Field.packed(s, 0, 15, 0, true);
        taskNumber = Field.zoned(s, 8, 4, 0, false, false, false);
        resp = Field.zoned(s, 54, 8, 0, true, true, true);
        resp2 = Field.zoned(s, 63, 8, 0, true, true, true);
        Field sqlcode = Field.zoned(s, 72, 8, 0, true, true, true);
        for (Field zero : new Field[] {utime, taskNumber, resp, resp2, sqlcode}) {
            Cobol.moveFigurative(Figurative.ZEROS, zero, cs);
        }
        Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(s, 12, 42, false), cs);
        Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(s, 81, 600, false), cs);

        Cobol.store(resp, BigDecimal.valueOf(eibResp), false, cs);
        Cobol.store(resp2, BigDecimal.valueOf(eibResp2), false, cs);
        text(12, 8, task.assignApplid());
        Cobol.move(eibTaskNumber, taskNumber, cs);
        text(20, 4, task.transid());
        long now = task.asktime();
        text(24, 10, CicsTask.formatDate(now, "DDMMYYYY", "/"));
        Storage hhmmss = new Storage(6);
        Cobol.move(CicsTask.formatTime(now, ""), Field.zoned(hhmmss, 0, 6, 0, false, false, false), cs);
        String hh = new String(hhmmss.bytes, 0, 2, cs);
        String mm = new String(hhmmss.bytes, 2, 2, cs);
        text(34, 8, hh + ":" + mm + ":" + mm);  // (CBSA's own format: the minutes twice)
        Cobol.store(utime, BigDecimal.valueOf(now), false, cs);
        text(42, 4, abcode);
        text(46, 8, program);
        text(81, 600, message.apply(textAt(54, 9), textAt(63, 9)));
    }

    /** As ABNDPROC's COMMAREA DTO. */
    AbndprocDfhcommarea toDto(Storage area) {
        AbndprocDfhcommarea d = new AbndprocDfhcommarea();
        d.setAbndUtimeKey(Cobol.num(Field.packed(area, 0, 15, 0, true), cs).longValue());
        d.setAbndTasknoKey(Cobol.num(Field.zoned(area, 8, 4, 0, false, false, false), cs).intValue());
        d.setAbndApplid(Cobol.text(Field.alphanumeric(area, 12, 8, false), cs));
        d.setAbndTranid(Cobol.text(Field.alphanumeric(area, 20, 4, false), cs));
        d.setAbndDate(Cobol.text(Field.alphanumeric(area, 24, 10, false), cs));
        d.setAbndTime(Cobol.text(Field.alphanumeric(area, 34, 8, false), cs));
        d.setAbndCode(Cobol.text(Field.alphanumeric(area, 42, 4, false), cs));
        d.setAbndProgram(Cobol.text(Field.alphanumeric(area, 46, 8, false), cs));
        d.setAbndRespcode(Cobol.num(Field.zoned(area, 54, 8, 0, true, true, true), cs).intValue());
        d.setAbndResp2Code(Cobol.num(Field.zoned(area, 63, 8, 0, true, true, true), cs).intValue());
        d.setAbndSqlcode(Cobol.num(Field.zoned(area, 72, 8, 0, true, true, true), cs).intValue());
        d.setAbndFreeform(Cobol.text(Field.alphanumeric(area, 81, 600, false), cs));
        return d;
    }

    Field whole() {
        return Field.alphanumeric(s, 0, LENGTH, false);
    }

    private void text(int at, int length, String value) {
        Cobol.move(value == null ? "" : value, Field.alphanumeric(s, at, length, false), cs);
    }

    private String textAt(int at, int length) {
        return new String(s.bytes, at, length, cs);
    }
}
