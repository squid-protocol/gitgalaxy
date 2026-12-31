package com.gitgalaxy.modernized.statement;

import com.gitgalaxy.modernized.batchjob.Money;

import java.math.BigDecimal;

/** One transaction as a statement needs it. */
public record CardTransaction(String cardNumber, String id, String description, BigDecimal amount) {

    /** From a record of the transactions sorted by card (copybook COSTM01). */
    public static CardTransaction parse(String record) {
        return new CardTransaction(record.substring(0, 16), record.substring(16, 32), record.substring(48, 148),
                Money.parse(record.substring(148, 159)));
    }
}
