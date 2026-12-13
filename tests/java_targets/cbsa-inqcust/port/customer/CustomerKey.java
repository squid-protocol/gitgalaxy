package com.gitgalaxy.modernized.customer;

/** A customer's identity: the bank branch's sort code and the customer number within it. */
public record CustomerKey(int sortCode, long number) {

    /** The highest customer number the 10-digit field holds. */
    public static final long MAX_NUMBER = 9_999_999_999L;

    /** A number kept to the field's ten digits (its high-order digits dropped), as the file's key stores it. */
    public static long tenDigits(long number) {
        return Math.floorMod(number, MAX_NUMBER + 1);
    }

    public CustomerKey withNumber(long other) {
        return new CustomerKey(sortCode, tenDigits(other));
    }

    /** As the file's key: six sort-code digits, then ten customer-number digits. */
    public String digits() {
        return String.format("%06d%010d", sortCode, number);
    }
}
