package com.gitgalaxy.modernized.errorlog;

/**
 * The ERROR-MSG of LGICUS01 and of LGICDB01: a date, a time, the signature and EM-VARIABLE. LGICDB01 signs as
 * LGICUS01 too (the source's own text), so one record serves both.
 */
public record LgicErrorMsg(String date, String time, String variable) {

    private static final int REQUEST_VARIABLE_LENGTH = 21;
    private static final int DATABASE_VARIABLE_LENGTH = 47;
    private static final int SQLCODE_LENGTH = 6;

    /** LGICUS01's 45-byte message. */
    public static LgicErrorMsg request(String date, String time, String what) {
        return new LgicErrorMsg(date, time, fit(what, REQUEST_VARIABLE_LENGTH));
    }

    /**
     * LGICDB01's 71-byte message. EM-VARIABLE ends in EM-SQLRC: a text moved over the whole group still has the
     * SQLCODE written into its last six bytes.
     */
    public static LgicErrorMsg inquiry(String date, String time, String variable, long sqlcode) {
        return new LgicErrorMsg(date, time,
                fit(variable, DATABASE_VARIABLE_LENGTH - SQLCODE_LENGTH) + signed5(sqlcode));
    }

    /** EM-VARIABLE before its SQLCODE: the customer number as the request carries it; no statement name is set. */
    public static String statement(String cusnum) {
        return " CNUM=" + fit(cusnum, 10) + fit("", 16) + " SQLCODE=";
    }

    /** The line the error log receives. */
    public String line() {
        return fit(date, 8) + " " + fit(time, 6) + " LGICUS01" + variable;
    }

    /** PIC +9(5): the sign, then the last five digits. */
    private static String signed5(long value) {
        return (value < 0 ? "-" : "+") + String.format("%05d", Math.abs(value) % 100000);
    }

    private static String fit(String text, int width) {
        return text.length() >= width ? text.substring(0, width) : text + " ".repeat(width - text.length());
    }
}
