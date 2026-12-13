package com.gitgalaxy.modernized.customer;

/**
 * A bank customer, as the CUSTOMER file holds one (CBSA copybook CUSTOMER).
 *
 * <p>Names and addresses are held without their fixed-width padding; dates as day / month / year, since the file may
 * hold dates no calendar has (an unset date of birth is 00/00/0000).
 */
public record Customer(
        String eyecatcher,
        CustomerKey key,
        String name,
        String address,
        CustomerDate dateOfBirth,
        int creditScore,
        CustomerDate creditScoreReviewDate) {

    /** A date as the customer file stores it: day, month and year, not necessarily a valid calendar date. */
    public record CustomerDate(int day, int month, int year) {

        /** As the file's DDMMYYYY digits. */
        public String digits() {
            return String.format("%02d%02d%04d", day, month, year);
        }

        public static CustomerDate ofDigits(String ddmmyyyy) {
            return new CustomerDate(
                    Integer.parseInt(ddmmyyyy.substring(0, 2)),
                    Integer.parseInt(ddmmyyyy.substring(2, 4)),
                    Integer.parseInt(ddmmyyyy.substring(4, 8)));
        }
    }
}
