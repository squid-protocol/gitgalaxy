package com.gitgalaxy.modernized.online;

import java.math.BigDecimal;

/** A record of the account file (copybook CVACT01Y). Text is at its full width; dates are {@code YYYY-MM-DD}. */
public record Account(String id, String activeStatus, BigDecimal balance, BigDecimal creditLimit,
        BigDecimal cashCreditLimit, String openDate, String expiryDate, String reissueDate, BigDecimal cycleCredit,
        BigDecimal cycleDebit, String zip, String group) {

    private static final int WIDTH = 300;

    /** What a program holds before it has read an account. */
    public static final Account NONE = new Account("0".repeat(11), " ", BigDecimal.ZERO, BigDecimal.ZERO,
            BigDecimal.ZERO, "", "", "", BigDecimal.ZERO, BigDecimal.ZERO, "", "");

    public static Account parse(String record) {
        return new Account(record.substring(0, 11), record.substring(11, 12), amount(record, 12), amount(record, 24),
                amount(record, 36), record.substring(48, 58), record.substring(58, 68), record.substring(68, 78),
                amount(record, 78), amount(record, 90), record.substring(102, 112), record.substring(112, 122));
    }

    public String format() {
        return Text.fit(Text.fit(id, 11) + Text.fit(activeStatus, 1) + zoned(balance) + zoned(creditLimit)
                + zoned(cashCreditLimit) + Text.fit(openDate, 10) + Text.fit(expiryDate, 10)
                + Text.fit(reissueDate, 10) + zoned(cycleCredit) + zoned(cycleDebit) + Text.fit(zip, 10)
                + Text.fit(group, 10), WIDTH);
    }

    private static String zoned(BigDecimal amount) {
        return Decimal.format(amount, 12, 2);
    }

    private static BigDecimal amount(String record, int at) {
        return Decimal.parse(record.substring(at, at + 12), 2);
    }
}
