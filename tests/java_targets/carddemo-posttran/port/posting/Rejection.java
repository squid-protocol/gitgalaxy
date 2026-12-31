package com.gitgalaxy.modernized.posting;

import com.gitgalaxy.modernized.batchjob.Text;

/** Why a daily transaction is not posted. */
public enum Rejection {
    INVALID_CARD(100, "INVALID CARD NUMBER FOUND"),
    ACCOUNT_NOT_FOUND(101, "ACCOUNT RECORD NOT FOUND"),
    OVER_LIMIT(102, "OVERLIMIT TRANSACTION"),
    ACCOUNT_EXPIRED(103, "TRANSACTION RECEIVED AFTER ACCT EXPIRATION");

    private final int code;
    private final String description;

    Rejection(int code, String description) {
        this.code = code;
        this.description = description;
    }

    /** What follows the transaction in its reject record. */
    public String trailer() {
        return Text.digits(code, 4) + Text.fit(description, 76);
    }
}
