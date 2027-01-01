package com.gitgalaxy.modernized.bank;

import com.gitgalaxy.modernized.dto.db2.ProctranRow;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;

import java.util.Map;

/** Rows of the PROCTRAN table: one per transaction processed. */
public final class TransactionRows {

    private TransactionRows() {
    }

    public static Map<String, Object> columns(ProctranRow row) {
        return Map.of(
                "hvProctranEyecatcher", row.getProctranEyecatcher(), "hvProctranSortCode", row.getProctranSortcode(),
                "hvProctranAccNumber", row.getProctranNumber(), "hvProctranDate", row.getProctranDate(),
                "hvProctranTime", row.getProctranTime(), "hvProctranRef", row.getProctranRef(),
                "hvProctranType", row.getProctranType(), "hvProctranDesc", row.getProctranDesc(),
                "hvProctranAmount", row.getProctranAmount());
    }

    /** A row as the programs log it when it cannot be stored: its fields in a line, the amount as packed decimal. */
    public static String logged(ProctranRow row) {
        byte[] amount = new byte[7];
        CobolRecords.putPacked(amount, 0, amount.length, 2, true, row.getProctranAmount());
        return Text.fit(row.getProctranEyecatcher(), 4) + Text.fit(row.getProctranSortcode(), 6)
                + Text.fit(row.getProctranNumber(), 8) + Text.fit(row.getProctranDate(), 10)
                + Text.fit(row.getProctranTime(), 6) + Text.fit(row.getProctranRef(), 12)
                + Text.fit(row.getProctranType(), 3) + Text.fit(row.getProctranDesc(), 40)
                + new String(amount, BankTask.CHARSET);
    }
}
