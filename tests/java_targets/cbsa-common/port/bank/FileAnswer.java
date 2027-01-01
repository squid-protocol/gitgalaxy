package com.gitgalaxy.modernized.bank;

/** What CICS answered to a file command: its response code, and the record when one was read (else null). */
public record FileAnswer<E>(int response, E record) {

    private static final int NOT_FOUND = 13;

    public boolean isNormal() {
        return response == 0;
    }

    public boolean isNotFound() {
        return response == NOT_FOUND;
    }
}
