package com.gitgalaxy.modernized.statement;

import com.gitgalaxy.modernized.batchjob.Text;

import java.math.BigDecimal;

/** Amounts as a statement prints them: nine places, a point, two decimals, and a minus sign or a space after them. */
final class PrintedAmount {

    private static final int WHOLE_DIGITS = 9;

    private PrintedAmount() {
    }

    /** {@code 000000123.45 }: a digit above the nine is dropped. */
    static String withZeros(BigDecimal amount) {
        String digits = Text.digits(amount.movePointRight(2).longValue(), WHOLE_DIGITS + 2);
        return digits.substring(0, WHOLE_DIGITS) + "." + digits.substring(WHOLE_DIGITS) + (amount.signum() < 0 ? "-" : " ");
    }

    /** {@code       123.45 }, and {@code          .45 } when there is no whole part. */
    static String withSpaces(BigDecimal amount) {
        String text = withZeros(amount);
        int zeros = 0;
        while (text.charAt(zeros) == '0') {
            zeros++;
        }
        return " ".repeat(zeros) + text.substring(zeros);
    }
}
