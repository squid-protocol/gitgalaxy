package com.gitgalaxy.modernized.batchjob;

import java.math.BigDecimal;

/**
 * A card transaction (copybooks CVTRA05Y and CVTRA06Y). Text read from a file is at its full width; the category and
 * the merchant's id are kept as their digits.
 */
public record Transaction(String id, String type, String category, String source, String description,
        BigDecimal amount, String merchantId, String merchantName, String merchantCity, String merchantZip,
        String cardNumber, String originated, String processed) {

    public static final int LENGTH = 350;
    public static final int AMOUNT_WIDTH = 11;

    /** What a program holds before it has read one. */
    public static final Transaction NONE = parse(" ".repeat(18) + "0000" + " ".repeat(110) + "0".repeat(20)
            + " ".repeat(198));

    public static Transaction parse(String record) {
        return new Transaction(record.substring(0, 16), record.substring(16, 18), record.substring(18, 22),
                record.substring(22, 32), record.substring(32, 132), Money.parse(record.substring(132, 143)),
                record.substring(143, 152), record.substring(152, 202), record.substring(202, 252),
                record.substring(252, 262), record.substring(262, 278), record.substring(278, 304),
                record.substring(304, 330));
    }

    public String format() {
        return Text.fit(id, 16) + Text.fit(type, 2) + Text.fit(category, 4) + Text.fit(source, 10)
                + Text.fit(description, 100) + Money.format(amount, AMOUNT_WIDTH) + Text.fit(merchantId, 9)
                + Text.fit(merchantName, 50) + Text.fit(merchantCity, 50) + Text.fit(merchantZip, 10)
                + Text.fit(cardNumber, 16) + Text.fit(originated, 26) + Text.fit(processed, 26) + " ".repeat(20);
    }

    public Transaction processedAt(String time) {
        return new Transaction(id, type, category, source, description, amount, merchantId, merchantName, merchantCity,
                merchantZip, cardNumber, originated, time);
    }
}
