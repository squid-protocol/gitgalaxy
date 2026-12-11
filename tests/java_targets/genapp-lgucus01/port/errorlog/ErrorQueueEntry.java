package com.gitgalaxy.modernized.errorlog;

/**
 * One entry of GenApp's error log (LGSTSQ): the region's SYSID, a blank, then the message, written to the CSMT
 * transient data queue and to a temporary storage queue -- GENAERRS, or GENA + xxxx when the message starts
 * "Q=xxxx" (the seven characters "Q=xxxx " are then dropped from it).
 *
 * <p>{@code length} counts the message as the caller passed it; the entry is that many characters plus the five of
 * "SYSID ", cut or blank-padded to it.
 */
public record ErrorQueueEntry(String queue, String text) {

    public static final String LOG_QUEUE = "CSMT";
    static final String DEFAULT_QUEUE = "GENAERRS";
    static final int MESSAGE = 90;

    public static ErrorQueueEntry of(String sysid, String message, int length) {
        String queue = DEFAULT_QUEUE;
        String msg = fit(message, MESSAGE);
        if (msg.startsWith("Q=")) {
            queue = "GENA" + msg.substring(2, 6);
            msg = fit(msg.substring(7), MESSAGE);
            length -= 7;
        }
        String entry = fit(sysid, 4) + " " + msg;
        return new ErrorQueueEntry(queue, fit(entry, Math.max(length + 5, 0)));
    }

    static String fit(String s, int width) {
        return s.length() >= width ? s.substring(0, width) : s + " ".repeat(width - s.length());
    }
}
