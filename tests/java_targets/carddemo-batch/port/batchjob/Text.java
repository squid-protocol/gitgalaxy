package com.gitgalaxy.modernized.batchjob;

/** Fixed-width text, as the records hold it. */
public final class Text {

    private Text() {
    }

    /** {@code value} cut or padded with spaces to {@code width}. */
    public static String fit(String value, int width) {
        return value.length() >= width ? value.substring(0, width) : value + " ".repeat(width - value.length());
    }

    /** {@code number} in {@code width} digits; higher digits are dropped, as a COBOL MOVE drops them. */
    public static String digits(long number, int width) {
        String digits = "0".repeat(width) + Math.abs(number);
        return digits.substring(digits.length() - width);
    }
}
