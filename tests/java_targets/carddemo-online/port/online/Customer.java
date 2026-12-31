package com.gitgalaxy.modernized.online;

/** A record of the customer file (copybook CVCUS01Y). Every field is at its full width; the date is {@code YYYY-MM-DD}. */
public record Customer(String id, String firstName, String middleName, String lastName, String addressLine1,
        String addressLine2, String city, String state, String country, String zip, String phone1, String phone2,
        String socialSecurityNumber, String governmentId, String birthDate, String transferAccountId,
        String primaryCardHolder, String creditScore) {

    public static Customer parse(String record) {
        return new Customer(record.substring(0, 9), record.substring(9, 34), record.substring(34, 59),
                record.substring(59, 84), record.substring(84, 134), record.substring(134, 184),
                record.substring(184, 234), record.substring(234, 236), record.substring(236, 239),
                record.substring(239, 249), record.substring(249, 264), record.substring(264, 279),
                record.substring(279, 288), record.substring(288, 308), record.substring(308, 318),
                record.substring(318, 328), record.substring(328, 329), record.substring(329, 332));
    }
}
