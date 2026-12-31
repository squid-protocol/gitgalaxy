package com.gitgalaxy.modernized.online;

/** A record of the card file (copybook CVACT02Y). Every field is at its full width; the date is {@code YYYY-MM-DD}. */
public record Card(String number, String accountId, String securityCode, String embossedName, String expiryDate,
        String activeStatus) {

    private static final int WIDTH = 150;

    public static Card parse(String record) {
        return new Card(record.substring(0, 16), record.substring(16, 27), record.substring(27, 30),
                record.substring(30, 80), record.substring(80, 90), record.substring(90, 91));
    }

    public String format() {
        return Text.fit(Text.fit(number, 16) + Text.fit(accountId, 11) + Text.fit(securityCode, 3)
                + Text.fit(embossedName, 50) + Text.fit(expiryDate, 10) + Text.fit(activeStatus, 1), WIDTH);
    }

    public String expiryYear() {
        return expiryDate.substring(0, 4);
    }

    public String expiryMonth() {
        return expiryDate.substring(5, 7);
    }

    public String expiryDay() {
        return expiryDate.substring(8, 10);
    }
}
