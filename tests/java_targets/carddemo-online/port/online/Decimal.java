package com.gitgalaxy.modernized.online;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.Locale;

/** Signed amounts as the records hold them (zoned: the last digit carries the sign) and as the screens show them. */
public final class Decimal {

    private static final String POSITIVE = "{ABCDEFGHI";
    private static final String NEGATIVE = "}JKLMNOPQR";

    private Decimal() {
    }

    /** The amount in a zoned field whose last {@code scale} digits are decimals. */
    public static BigDecimal parse(String zoned, int scale) {
        int last = zoned.length() - 1;
        char sign = zoned.charAt(last);
        boolean negative = NEGATIVE.indexOf(sign) >= 0;
        int digit = Math.max(POSITIVE.indexOf(sign), NEGATIVE.indexOf(sign));
        long units = Text.number(digit < 0 ? zoned : zoned.substring(0, last) + digit);
        return BigDecimal.valueOf(negative ? -units : units, scale);
    }

    /** {@code amount} as a zoned field of {@code width} digits; digits that do not fit are dropped at both ends. */
    public static String format(BigDecimal amount, int width, int scale) {
        String digits = Text.digits(units(amount, scale), width);
        int last = digits.charAt(width - 1) - '0';
        return digits.substring(0, width - 1) + (amount.signum() < 0 ? NEGATIVE : POSITIVE).charAt(last);
    }

    /** {@code amount} with a leading sign, {@code whole} digits and two decimals, such as {@code -00000042.50}. */
    public static String signed(BigDecimal amount, int whole) {
        String digits = Text.digits(units(amount, 2), whole + 2);
        boolean negative = amount.signum() < 0 && !digits.matches("0+");
        return (negative ? "-" : "+") + digits.substring(0, whole) + "." + digits.substring(whole);
    }

    /** {@code amount} as {@code +ZZZ,ZZZ,ZZZ.99}: a sign, nine grouped whole digits, two decimals. */
    public static String grouped(BigDecimal amount) {
        long cents = Math.abs(units(amount, 2));
        long whole = cents / 100 % 1_000_000_000L;
        String digits = whole == 0 ? "" : String.format(Locale.US, "%,d", whole);
        return (amount.signum() < 0 ? "-" : "+") + String.format(Locale.ROOT, "%11s.%02d", digits, cents % 100);
    }

    private static long units(BigDecimal amount, int scale) {
        return amount.setScale(scale, RoundingMode.DOWN).unscaledValue().longValueExact();
    }
}
