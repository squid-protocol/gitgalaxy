package com.gitgalaxy.modernized.online;

/** Which customer and account a card belongs to (copybook CVACT03Y). Every field is at its full width. */
public record CrossReference(String cardNumber, String customerId, String accountId, String filler) {

    public static CrossReference parse(String record) {
        return new CrossReference(record.substring(0, 16), record.substring(16, 25), record.substring(25, 36),
                record.substring(36, 50));
    }
}
