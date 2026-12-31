package com.gitgalaxy.modernized.statement;

import com.gitgalaxy.modernized.batchjob.Money;

import java.math.BigDecimal;
import java.util.List;

/** What the statement of one card says, however it is laid out. */
public record Statement(Customer customer, String accountId, BigDecimal balance, List<CardTransaction> transactions) {

    private static final int TOTAL_DIGITS = 11;

    /** The sum of the transactions. The running total holds nine digits before the point and drops any above them. */
    public BigDecimal total() {
        BigDecimal total = BigDecimal.ZERO;
        for (CardTransaction transaction : transactions) {
            total = Money.truncate(total.add(transaction.amount()), TOTAL_DIGITS);
        }
        return total;
    }
}
