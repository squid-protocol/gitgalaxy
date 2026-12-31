package com.gitgalaxy.modernized.online;

/** Fixed-width text, as the screens and records hold it. */
public final class Text {

    private Text() {
    }

    /** {@code value} cut or padded with spaces to {@code width}. */
    public static String fit(String value, int width) {
        String text = value == null ? "" : value;
        return text.length() >= width ? text.substring(0, width) : text + " ".repeat(width - text.length());
    }

    /** True when a field was left empty: all spaces, or nothing sent by the terminal. */
    public static boolean isEmpty(String field) {
        return field.isBlank() || isUnsent(field);
    }

    /** True when the terminal sent nothing for a field (LOW-VALUES). */
    public static boolean isUnsent(String field) {
        return field.chars().allMatch(c -> c == 0);
    }

    public static boolean isNumeric(String field) {
        return field.chars().allMatch(c -> c >= '0' && c <= '9');
    }

    public static boolean isZeros(String field) {
        return field.chars().allMatch(c -> c == '0');
    }

    /** The letters a to z in upper case; nothing else changes. */
    public static String upperCase(String field) {
        StringBuilder upper = new StringBuilder(field.length());
        field.chars().forEach(c -> upper.append((char) (c >= 'a' && c <= 'z' ? c - 32 : c)));
        return upper.toString();
    }

    /** What was typed, or LOW-VALUES when the field is empty or still holds the star that marks a missing one. */
    public static String typedOrUnsent(String field) {
        return field.isBlank() || field.stripTrailing().equals("*") ? "\0".repeat(field.length()) : field;
    }

    /** {@code number} in {@code width} digits; higher digits are dropped, as a COBOL MOVE drops them. */
    public static String digits(long number, int width) {
        String digits = "0".repeat(width) + Math.abs(number);
        return digits.substring(digits.length() - width);
    }

    /**
     * The whole number in a text field that is moved to a numeric one as wide: blanks and commas do not count, what
     * follows the last whole digit is dropped, and text with anything else in it is 0.
     */
    public static long enteredNumber(String field) {
        String whole = field.replaceFirst("\\..*$", "").replaceFirst("[^0-9]+$", "");
        String digits = whole.stripLeading().replaceFirst("^[+-]", "").replaceAll("[\\s,]", "");
        return digits.matches("[0-9]+") ? Long.parseLong(digits) : 0;
    }

    /** The value of a zoned number: a character that is no digit counts for its low four bits. */
    public static long number(String zoned) {
        long value = 0;
        for (char c : zoned.toCharArray()) {
            value = value * 10 + (c & 0x0F) % 10;
        }
        return value;
    }
}
