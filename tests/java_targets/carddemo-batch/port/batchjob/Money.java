package com.gitgalaxy.modernized.batchjob;

import java.math.BigDecimal;
import java.math.RoundingMode;

/** Signed amounts with two decimals, as the records hold them: digits only, the last one carrying the sign. */
public final class Money {

    private static final String POSITIVE = "{ABCDEFGHI";
    private static final String NEGATIVE = "}JKLMNOPQR";

    private Money() {
    }

    public static BigDecimal parse(String field) {
        int last = field.length() - 1;
        char sign = field.charAt(last);
        boolean negative = NEGATIVE.indexOf(sign) >= 0;
        int digit = Math.max(POSITIVE.indexOf(sign), NEGATIVE.indexOf(sign));
        long cents = Masters.number(digit < 0 ? field : field.substring(0, last) + digit);
        return BigDecimal.valueOf(negative ? -cents : cents, 2);
    }

    /** {@code amount} as a field of {@code width} digits, which keeps what {@link #truncate} keeps. */
    public static String format(BigDecimal amount, int width) {
        String digits = Text.digits(cents(amount), width);
        int last = digits.charAt(width - 1) - '0';
        return digits.substring(0, width - 1) + (amount.signum() < 0 ? NEGATIVE : POSITIVE).charAt(last);
    }

    /** What a field of {@code width} digits keeps of {@code amount}: no third decimal, no digits above its width. */
    public static BigDecimal truncate(BigDecimal amount, int width) {
        return BigDecimal.valueOf(cents(amount), 2).remainder(BigDecimal.TEN.pow(width - 2));
    }

    private static long cents(BigDecimal amount) {
        return amount.setScale(2, RoundingMode.DOWN).unscaledValue().longValueExact();
    }
}
