package com.gitgalaxy.modernized.report;

import com.gitgalaxy.modernized.batchjob.Transaction;

/** The first and last day the report covers, both {@code YYYY-MM-DD}. */
public record Period(String start, String end) {

    public static Period parse(String record) {
        return new Period(record.substring(0, 10), record.substring(11, 21));
    }

    public boolean contains(Transaction transaction) {
        String day = transaction.processed().substring(0, 10);
        return day.compareTo(start) >= 0 && day.compareTo(end) <= 0;
    }
}
