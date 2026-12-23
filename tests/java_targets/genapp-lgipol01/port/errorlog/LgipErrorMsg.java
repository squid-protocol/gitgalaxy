package com.gitgalaxy.modernized.errorlog;

/** The ERROR-MSG of the two inquire-policy programs: when a request failed, in which program, and what about. */
public record LgipErrorMsg(String program, String date, String time, String variable) {

    /** LGIPOL01's EM-VARIABLE is PIC X(21): a 45-character line. */
    public static LgipErrorMsg request(String date, String time, String what) {
        return new LgipErrorMsg("LGIPOL01", date, time, fit(what, 21));
    }

    /** LGIPDB01's EM-VARIABLE: the numbers as the request carries them, the statement and its SQLCODE. */
    public static LgipErrorMsg statement(String date, String time, String cusnum, String polnum, String sqlreq,
            long sqlcode) {
        String variable = " CNUM=" + fit(cusnum, 10) + " PNUM=" + fit(polnum, 10) + fit(sqlreq, 16) + " SQLCODE=";
        return new LgipErrorMsg("LGIPDB01", date, time, variable + signed5(sqlcode));
    }

    /** LGIPDB01's text moved over the whole of EM-VARIABLE (63 characters), which still ends in the SQLCODE. */
    public static LgipErrorMsg database(String date, String time, String what, long sqlcode) {
        return new LgipErrorMsg("LGIPDB01", date, time, fit(what, 57) + signed5(sqlcode));
    }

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
