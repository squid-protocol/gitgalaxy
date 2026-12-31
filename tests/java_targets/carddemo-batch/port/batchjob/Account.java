package com.gitgalaxy.modernized.batchjob;

import java.math.BigDecimal;

/** A record of the account file (copybook CVACT01Y). What a program does not change stays exactly as it was read. */
public record Account(String record) {

    private static final int AMOUNT_WIDTH = 12;
    private static final int BALANCE = 12;
    private static final int CREDIT_LIMIT = 24;
    private static final int CASH_CREDIT_LIMIT = 36;
    private static final int CYCLE_CREDIT = 78;
    private static final int CYCLE_DEBIT = 90;

    /** What a program holds before it has read one. */
    public static final Account NONE = new Account("0".repeat(11) + " " + "0".repeat(36) + " ".repeat(30)
            + "0".repeat(24) + " ".repeat(198));

    public String id() {
        return record.substring(0, 11);
    }

    public BigDecimal balance() {
        return amount(BALANCE);
    }

    public BigDecimal creditLimit() {
        return amount(CREDIT_LIMIT);
    }

    public String activeStatus() {
        return record.substring(11, 12);
    }

    public BigDecimal cashCreditLimit() {
        return amount(CASH_CREDIT_LIMIT);
    }

    /** {@code YYYY-MM-DD}, as every date of the record. */
    public String openDate() {
        return record.substring(48, 58);
    }

    public String reissueDate() {
        return record.substring(68, 78);
    }

    public String expirationDate() {
        return record.substring(58, 68);
    }

    /** The sum of the positive amounts posted since the billing cycle began. */
    public BigDecimal cycleCredit() {
        return amount(CYCLE_CREDIT);
    }

    /** The sum of the negative amounts posted since the billing cycle began, itself negative. */
    public BigDecimal cycleDebit() {
        return amount(CYCLE_DEBIT);
    }

    /** The disclosure group, which sets the interest rates. */
    public String group() {
        return record.substring(112, 122);
    }

    public Account withBalance(BigDecimal amount) {
        return with(BALANCE, amount);
    }

    public Account withCycleCredit(BigDecimal amount) {
        return with(CYCLE_CREDIT, amount);
    }

    public Account withCycleDebit(BigDecimal amount) {
        return with(CYCLE_DEBIT, amount);
    }

    private BigDecimal amount(int offset) {
        return Money.parse(record.substring(offset, offset + AMOUNT_WIDTH));
    }

    private Account with(int offset, BigDecimal amount) {
        return new Account(record.substring(0, offset) + Money.format(amount, AMOUNT_WIDTH)
                + record.substring(offset + AMOUNT_WIDTH));
    }
}
