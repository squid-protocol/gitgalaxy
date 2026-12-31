package com.gitgalaxy.modernized.statement;

import com.gitgalaxy.modernized.batchjob.Text;

/** The addressee of a statement, with name and address as they are printed. */
public record Customer(String name, String addressLine1, String addressLine2, String cityLine, String ficoScore) {

    private static final int NAME_WIDTH = 75;

    /** From a record of the customer file (copybook CUSTREC). */
    public static Customer parse(String record) {
        String name = firstWords(record.substring(9, 34), record.substring(34, 59), record.substring(59, 84));
        String cityLine = firstWords(record.substring(184, 234), record.substring(234, 236), record.substring(236, 239),
                record.substring(239, 249));
        return new Customer(Text.fit(name, NAME_WIDTH), record.substring(84, 134), record.substring(134, 184), cityLine,
                record.substring(329, 332));
    }

    /** The first word of each field, each followed by a space: "New York" is only "New". */
    private static String firstWords(String... fields) {
        StringBuilder line = new StringBuilder();
        for (String field : fields) {
            line.append(Excerpt.before(" ", field)).append(' ');
        }
        return line.toString();
    }
}
