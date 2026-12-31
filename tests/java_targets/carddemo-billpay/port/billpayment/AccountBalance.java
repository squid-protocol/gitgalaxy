package com.gitgalaxy.modernized.billpayment;

import com.gitgalaxy.modernized.online.Decimal;

import java.math.BigDecimal;

/** An account record (copybook CVACT01Y) of which the payment reads and changes only the balance. */
record AccountBalance(String record) {

    private static final int START = 12;
    private static final int END = 24;

    BigDecimal amount() {
        return Decimal.parse(record.substring(START, END), 2);
    }

    AccountBalance less(BigDecimal payment) {
        String balance = Decimal.format(amount().subtract(payment), END - START, 2);
        return new AccountBalance(record.substring(0, START) + balance + record.substring(END));
    }
}
