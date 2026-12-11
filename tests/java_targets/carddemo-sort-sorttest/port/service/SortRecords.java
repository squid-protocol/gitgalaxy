package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.transaction.TransactionSort.Transaction;
import java.nio.charset.Charset;

/**
 * The 350-byte transaction record of SORTIN and SORTOUT (CVTRA05Y), read only where the step needs it: the card
 * number TRAN-CARD-NUM (offset 263, 16 digits, zoned) and the processing date TRAN-PROC-DT (offset 305, 10 characters).
 */
final class SortRecords {

    static final int LENGTH = 350;
    private static final int CARD_OFFSET = 262;
    private static final int CARD_LENGTH = 16;
    private static final int DATE_OFFSET = 304;
    private static final int DATE_LENGTH = 10;

    private final Charset cs;

    SortRecords(Charset cs) {
        this.cs = cs;
    }

    String processDate(byte[] record) {
        return CobolRecords.text(record, DATE_OFFSET, DATE_LENGTH, cs);
    }

    Transaction transaction(byte[] record) {
        return new Transaction(CobolRecords.zoned(record, CARD_OFFSET, CARD_LENGTH, 0, cs), processDate(record), record);
    }
}
