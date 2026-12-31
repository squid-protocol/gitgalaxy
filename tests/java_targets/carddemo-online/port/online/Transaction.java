package com.gitgalaxy.modernized.online;

import java.math.BigDecimal;

/**
 * A record of the transaction file (copybook CVTRA05Y). Text read from the file is at its full width; the category
 * and the merchant's id are kept as their digits.
 */
public record Transaction(String id, String type, String category, String source, String description,
        BigDecimal amount, String merchantId, String merchantName, String merchantCity, String merchantZip,
        String cardNumber, String originated, String processed, String filler) {

    public static final int ID_WIDTH = 16;

    /** A key above every transaction's, to browse back from the end of the file. */
    public static final String AFTER_ALL = "\u00FF".repeat(ID_WIDTH);

    /** What a program holds before it has read a transaction: spaces and zeros. */
    public static final Transaction NONE = new Transaction("0".repeat(ID_WIDTH), "", "0000", "", "", BigDecimal.ZERO,
            "000000000", "", "", "", "", "", "", "");

    /** The id of the transaction after this one. */
    public String nextId() {
        return Text.digits(Text.enteredNumber(id) + 1, ID_WIDTH);
    }

    public static Transaction parse(String record) {
        return new Transaction(record.substring(0, 16), record.substring(16, 18), record.substring(18, 22),
                record.substring(22, 32), record.substring(32, 132), Decimal.parse(record.substring(132, 143), 2),
                record.substring(143, 152), record.substring(152, 202), record.substring(202, 252),
                record.substring(252, 262), record.substring(262, 278), record.substring(278, 304),
                record.substring(304, 330), record.substring(330, 350));
    }

    public String format() {
        return Text.fit(id, ID_WIDTH) + Text.fit(type, 2) + Text.fit(category, 4) + Text.fit(source, 10)
                + Text.fit(description, 100) + Decimal.format(amount, 11, 2) + Text.fit(merchantId, 9)
                + Text.fit(merchantName, 50) + Text.fit(merchantCity, 50) + Text.fit(merchantZip, 10)
                + Text.fit(cardNumber, 16) + Text.fit(originated, 26) + Text.fit(processed, 26) + Text.fit(filler, 20);
    }
}
