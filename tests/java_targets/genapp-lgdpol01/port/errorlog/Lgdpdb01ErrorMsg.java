package com.gitgalaxy.modernized.errorlog;

/** LGDPDB01's ERROR-MSG: when its delete from the POLICY table failed, for which customer and policy, and how. */
public record Lgdpdb01ErrorMsg(String date, String time, String variable, long sqlcode) {

    private static final int VARIABLE_LENGTH = 57;

    /** EM-VARIABLE before its SQLCODE: the numbers as the request carries them, and the statement. */
    public static String statement(String cusnum, String polnum, String sqlreq) {
        return " CNUM=" + fit(cusnum, 10) + " PNUM=" + fit(polnum, 10) + fit(sqlreq, 16) + " SQLCODE=";
    }

    /** The 87-character line; a text moved over EM-VARIABLE still ends in the SQLCODE. */
    public String line() {
        return fit(date, 8) + " " + fit(time, 6) + " LGDPDB01" + fit(variable, VARIABLE_LENGTH) + signed5(sqlcode);
    }

    /** PIC +9(5): the sign, then the last five digits. */
    private static String signed5(long value) {
        return (value < 0 ? "-" : "+") + String.format("%05d", Math.abs(value) % 100000);
    }

    private static String fit(String text, int width) {
        return text.length() >= width ? text.substring(0, width) : text + " ".repeat(width - text.length());
    }
}
