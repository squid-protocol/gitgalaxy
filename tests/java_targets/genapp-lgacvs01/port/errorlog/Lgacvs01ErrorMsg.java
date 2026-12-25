package com.gitgalaxy.modernized.errorlog;

/** LGACVS01's ERROR-MSG: when its write of the customer file failed, for which customer, and how. */
public record Lgacvs01ErrorMsg(String date, String time, Variable variable) {

    /** EM-VARIABLE: the customer number as the request carries it, and the command's RESP and RESP2. */
    public record Variable(String cusnum, long resprc, long resp2rc) {
    }

    /** The 85-character line. */
    public String line() {
        return fit(date, 8) + " " + fit(time, 6) + " LGACVS01"
                + " CNUM=" + fit(variable.cusnum(), 10) + " Write file KSDSCUST"
                + " RESP=" + signed5(variable.resprc()) + " RESP2=" + signed5(variable.resp2rc());
    }

    /** PIC +9(5): the sign, then the last five digits. */
    private static String signed5(long value) {
        return (value < 0 ? "-" : "+") + String.format("%05d", Math.abs(value) % 100000);
    }

    private static String fit(String text, int width) {
        return text.length() >= width ? text.substring(0, width) : text + " ".repeat(width - text.length());
    }
}
