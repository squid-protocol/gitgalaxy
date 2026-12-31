package com.gitgalaxy.modernized.batchjob;

/** Which customer and account a card belongs to (copybook CVACT03Y). Every field is at its full width. */
public record CrossReference(String cardNumber, String customerId, String accountId) {

    /** What a program holds before it has read one. */
    public static final CrossReference NONE = new CrossReference(" ".repeat(16), "0".repeat(9), "0".repeat(11));

    public static CrossReference parse(String record) {
        return new CrossReference(record.substring(0, 16), record.substring(16, 25), record.substring(25, 36));
    }
}
