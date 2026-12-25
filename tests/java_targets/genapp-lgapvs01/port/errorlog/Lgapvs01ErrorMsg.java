package com.gitgalaxy.modernized.errorlog;

/** LGAPVS01's ERROR-MSG: when its write of the policy file failed, for which policy and customer, and how. */
public record Lgapvs01ErrorMsg(String date, String time, Variable variable) {

    /** EM-VARIABLE: the policy and customer numbers as the request carries them, and the RESP and RESP2. */
    public record Variable(String polnum, String cusnum, long resprc, long resp2rc) {
    }

    /** The 101-character line. */
    public String line() {
        return fit(date, 8) + " " + fit(time, 6) + " LGAPVS01"
                + " PNUM=" + fit(variable.polnum(), 10) + " CNUM=" + fit(variable.cusnum(), 10)
                + " Write file KSDSPOLY"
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
