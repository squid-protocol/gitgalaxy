package com.gitgalaxy.modernized.online;

/** The messages every CardDemo screen shares (copybook CSMSG01Y). */
public final class Messages {

    public static final String THANK_YOU = "Thank you for using CardDemo application...";
    public static final String INVALID_KEY = "Invalid key pressed. Please see below...";

    /** The width of the message line the card and account screens keep. */
    public static final int WIDTH = 75;

    /** The line the card and account screens show for a file command that failed. */
    public static String fileError(String operation, String file, FileAnswer answer) {
        return Text.fit("File Error: " + Text.fit(operation, 8) + " on " + Text.fit(file, 9)
                + " returned RESP " + code(answer.response()) + ",RESP2 " + code(answer.reason()), WIDTH);
    }

    /** A response code as those lines show it: nine digits and a space. */
    public static String code(int response) {
        return Text.digits(response, 9) + " ";
    }

    private Messages() {
    }
}
