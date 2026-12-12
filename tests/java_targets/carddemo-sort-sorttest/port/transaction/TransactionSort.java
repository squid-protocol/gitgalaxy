package com.gitgalaxy.modernized.transaction;

import java.math.BigDecimal;
import java.util.Comparator;
import java.util.List;

/**
 * The rules of the sort step, as DFSORT's control statements state them:
 * {@code SORT FIELDS=(TRAN-CARD-NUM,A)} and {@code INCLUDE COND=(TRAN-PROC-DT,EQ,PARM-DATE)} with PARM-DATE
 * C'2022-06-02'. The records pass through unchanged; only which ones, and in what order, is decided here.
 * Equal keys keep their input order (the COBOL SORT as GnuCOBOL runs it, and the lowering's assumption, register F4:
 * the case has one record per card, so no two keys are equal).
 */
public final class TransactionSort {

    /** The date the INCLUDE keeps (SYMNAMES PARM-DATE). */
    public static final String PROCESS_DATE = "2022-06-02";

    /** A transaction as the sort sees it: its two fields and the record it carries through untouched. */
    public record Transaction(BigDecimal cardNumber, String processDate, byte[] record) {
    }

    private static final Comparator<Transaction> BY_CARD = Comparator.comparing(Transaction::cardNumber);

    /** INCLUDE COND=(TRAN-PROC-DT,EQ,PARM-DATE): an exact text match, so the day before, after and a year earlier drop out. */
    public boolean includes(String processDate) {
        return PROCESS_DATE.equals(processDate);
    }

    /** SORT FIELDS=(TRAN-CARD-NUM,A): ascending by card number, stable. */
    public List<Transaction> sorted(List<Transaction> kept) {
        return kept.stream().sorted(BY_CARD).toList();
    }
}
