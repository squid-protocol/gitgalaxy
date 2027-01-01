package com.gitgalaxy.modernized.bank;

import com.gitgalaxy.modernized.dto.db2.ProctranRow;

import java.util.Map;

/** Rows of the PROCTRAN table: one per transaction processed. */
public final class TransactionRows {

    /** A row as the programs log it when it cannot be stored. */
    private static final AreaLayout<ProctranRow> LOGGED = AreaLayout.of(ProctranRow.class, ProctranRow::new,
            "proctranEyecatcher:4", "proctranSortcode:6", "proctranNumber:8", "proctranDate:10", "proctranTime:6",
            "proctranRef:12", "proctranType:3", "proctranDesc:40", "proctranAmount:p12.2");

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

    public static String logged(ProctranRow row) {
        return LOGGED.text(row);
    }
}
