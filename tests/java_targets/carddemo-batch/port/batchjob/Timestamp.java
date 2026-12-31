package com.gitgalaxy.modernized.batchjob;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;

/** Times as the transaction records hold them, such as {@code 2022-07-18-10.30.15.000000}. */
public final class Timestamp {

    // Hundredths of a second, then four zeros.
    private static final DateTimeFormatter FORMAT = DateTimeFormatter.ofPattern("yyyy-MM-dd-HH.mm.ss.SS'0000'");

    private Timestamp() {
    }

    public static String format(LocalDateTime time) {
        return time.format(FORMAT);
    }
}
