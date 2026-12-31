package com.gitgalaxy.modernized.online;

/** A record of the customer file (copybook CVCUS01Y). Every field is at its full width; the date is {@code YYYY-MM-DD}. */
public record Customer(String id, String firstName, String middleName, String lastName, String addressLine1,
        String addressLine2, String city, String state, String country, String zip, String phone1, String phone2,
        String socialSecurityNumber, String governmentId, String birthDate, String transferAccountId,
        String primaryCardHolder, String creditScore) {

    private static final int WIDTH = 500;

    /** What a program holds before it has read a customer. */
    public static final Customer NONE = parse(Text.fit("0".repeat(9), 279) + "0".repeat(9) + " ".repeat(41) + "000");

    public static Customer parse(String record) {
        return new Customer(record.substring(0, 9), record.substring(9, 34), record.substring(34, 59),
                record.substring(59, 84), record.substring(84, 134), record.substring(134, 184),
                record.substring(184, 234), record.substring(234, 236), record.substring(236, 239),
                record.substring(239, 249), record.substring(249, 264), record.substring(264, 279),
                record.substring(279, 288), record.substring(288, 308), record.substring(308, 318),
                record.substring(318, 328), record.substring(328, 329), record.substring(329, 332));
    }

    public String format() {
        return Text.fit(Text.fit(id, 9) + Text.fit(firstName, 25) + Text.fit(middleName, 25) + Text.fit(lastName, 25)
                + Text.fit(addressLine1, 50) + Text.fit(addressLine2, 50) + Text.fit(city, 50) + Text.fit(state, 2)
                + Text.fit(country, 3) + Text.fit(zip, 10) + Text.fit(phone1, 15) + Text.fit(phone2, 15)
                + Text.fit(socialSecurityNumber, 9) + Text.fit(governmentId, 20) + Text.fit(birthDate, 10)
                + Text.fit(transferAccountId, 10) + Text.fit(primaryCardHolder, 1) + Text.fit(creditScore, 3), WIDTH);
    }
}
