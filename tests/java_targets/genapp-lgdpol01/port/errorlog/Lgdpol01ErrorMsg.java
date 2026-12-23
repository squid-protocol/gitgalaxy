package com.gitgalaxy.modernized.errorlog;

/** LGDPOL01's ERROR-MSG: when the program could not take a request, and why. */
public record Lgdpol01ErrorMsg(String date, String time, String variable) {

    /** The 45-character line: EM-VARIABLE is PIC X(21). */
    public String line() {
        return fit(date, 8) + " " + fit(time, 6) + " LGDPOL01" + fit(variable, 21);
    }

    private static String fit(String text, int width) {
        return text.length() >= width ? text.substring(0, width) : text + " ".repeat(width - text.length());
    }
}
