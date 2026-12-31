package com.gitgalaxy.modernized.online;

/** What a file command answers: the CICS response codes, and the record's text when there is one. */
public record FileAnswer(int response, int reason, String record) {

    public static final int NORMAL = 0;
    public static final int NOT_FOUND = 13;
    public static final int DUPLICATE_RECORD = 14;
    public static final int DUPLICATE_KEY = 15;
    public static final int END_OF_FILE = 20;

    public boolean normal() {
        return response == NORMAL;
    }
}
