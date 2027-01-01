package com.gitgalaxy.modernized.bank;

/** What Db2 answered: its SQLCODE, and the row when one was read (else null). */
public record SqlAnswer<R>(int code, R row) {

    private static final int NO_ROW = 100;

    public boolean isNormal() {
        return code == 0;
    }

    public boolean isNoRow() {
        return code == NO_ROW;
    }
}
