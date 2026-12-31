package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.batchjob.BatchStep;
import com.gitgalaxy.modernized.dto.contract.Cbstm03bLkM03bArea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.statementfiles.FileRequests;

import java.math.BigDecimal;

/** The 1040-byte block a caller of CBSTM03B passes: file, operation, status, key, key length and record. */
final class RequestBlock {

    private static final int STATUS = 9;
    private static final int KEY_LENGTH = 25;
    private static final int RECORD = 40;
    private static final int RECORD_LENGTH = 1000;

    private RequestBlock() {
    }

    static void read(byte[] block, Cbstm03bLkM03bArea area) {
        area.setLkM03BDd(text(block, 0, 8));
        area.setLkM03BOper(text(block, 8, 1));
        area.setLkM03BRc(text(block, STATUS, 2));
        area.setLkM03BKey(text(block, 11, KEY_LENGTH));
        BigDecimal keyLength = CobolRecords.zoned(block, 36, 4, 0, BatchStep.CHARSET);
        area.setLkM03BKeyLn(keyLength == null ? 0 : keyLength.intValue());
        area.setLkM03BFldt(text(block, RECORD, RECORD_LENGTH));
    }

    /** Only the status and the record change in the caller's block. */
    static void write(Cbstm03bLkM03bArea area, byte[] block) {
        CobolRecords.putText(block, STATUS, 2, area.getLkM03BRc(), BatchStep.CHARSET);
        CobolRecords.putText(block, RECORD, RECORD_LENGTH, area.getLkM03BFldt(), BatchStep.CHARSET);
    }

    static void put(FileRequests.Answer answer, Cbstm03bLkM03bArea area) {
        area.setLkM03BRc(answer.status());
        if (answer.record() != null) {
            area.setLkM03BFldt(CobolRecords.fit(answer.record(), RECORD_LENGTH, BatchStep.CHARSET));
        }
    }

    static FileRequests.Request request(Cbstm03bLkM03bArea area) {
        return new FileRequests.Request(orEmpty(area.getLkM03BDd()).stripTrailing(), orEmpty(area.getLkM03BOper()),
                CobolRecords.fit(orEmpty(area.getLkM03BKey()), KEY_LENGTH, BatchStep.CHARSET),
                area.getLkM03BKeyLn() == null ? 0 : area.getLkM03BKeyLn());
    }

    private static String text(byte[] block, int offset, int length) {
        return CobolRecords.text(block, offset, length, BatchStep.CHARSET);
    }

    private static String orEmpty(String text) {
        return text == null ? "" : text;
    }
}
