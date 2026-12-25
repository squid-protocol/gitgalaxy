package com.gitgalaxy.modernized.errorlog;

/**
 * The ERROR-MSG of the add-customer programs: a date, a time, the program's name and EM-VARIABLE. LGACUS01's is 45
 * bytes; LGACDB01's and LGACDB02's are 71 and end in the SQLCODE.
 */
public record LgacErrorMsg(String date, String time, String program, String variable) {

    private static final int FRONT_END_VARIABLE_LENGTH = 21;
    private static final int DATABASE_VARIABLE_LENGTH = 47;
    private static final int SQLCODE_LENGTH = 6;

    /** LGACUS01's message. */
    public static LgacErrorMsg frontEnd(String date, String time, String what) {
        return new LgacErrorMsg(date, time, "LGACUS01", fit(what, FRONT_END_VARIABLE_LENGTH));
    }

    /**
     * A database program's message. EM-VARIABLE ends in EM-SQLRC: a text moved over the whole group still has the
     * SQLCODE written into its last six bytes.
     */
    public static LgacErrorMsg database(String date, String time, String program, String variable, long sqlcode) {
        return new LgacErrorMsg(date, time, program,
                fit(variable, DATABASE_VARIABLE_LENGTH - SQLCODE_LENGTH) + signed5(sqlcode));
    }

    /** EM-VARIABLE before its SQLCODE: the failed statement's name; neither program ever sets the customer number. */
    public static String statement(String name) {
        return " CNUM=" + fit("", 10) + fit(name, 16) + " SQLCODE=";
    }

    /** The line the error log receives. */
    public String line() {
        return fit(date, 8) + " " + fit(time, 6) + " " + program + variable;
    }

    /** PIC +9(5): the sign, then the last five digits. */
    private static String signed5(long value) {
        return (value < 0 ? "-" : "+") + String.format("%05d", Math.abs(value) % 100000);
    }

    private static String fit(String text, int width) {
        return text.length() >= width ? text.substring(0, width) : text + " ".repeat(width - text.length());
    }
}
