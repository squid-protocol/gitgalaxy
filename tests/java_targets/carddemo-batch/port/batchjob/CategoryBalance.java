package com.gitgalaxy.modernized.batchjob;

import java.math.BigDecimal;

/** What one account owes for one transaction type and category (copybook CVTRA01Y). */
public record CategoryBalance(String accountId, String type, String category, BigDecimal balance, String filler) {

    private static final int BALANCE_WIDTH = 11;


    public static CategoryBalance parse(String record) {
        return new CategoryBalance(record.substring(0, 11), record.substring(11, 13), record.substring(13, 17),
                Money.parse(record.substring(17, 28)), record.substring(28, 50));
    }

    /** A new balance of zero for {@code key}. */
    public static CategoryBalance opened(String key, String filler) {
        return new CategoryBalance(key.substring(0, 11), key.substring(11, 13), key.substring(13, 17),
                BigDecimal.ZERO, filler);
    }

    public String format() {
        return key(accountId, type, category) + Money.format(balance, BALANCE_WIDTH) + filler;
    }

    public static String key(String accountId, String type, String category) {
        return accountId + type + category;
    }

    public CategoryBalance add(BigDecimal amount) {
        return new CategoryBalance(accountId, type, category, balance.add(amount), filler);
    }
}
