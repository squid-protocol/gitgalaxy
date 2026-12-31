package com.gitgalaxy.modernized.online;

/** Why a request cannot go on, and the field where the user has to put it right. Rules throw it to end a turn. */
public final class Rejection extends RuntimeException {

    private static final long serialVersionUID = 1L;

    public final String field;

    public Rejection(String message, String field) {
        super(message, null, false, false);
        this.field = field;
    }
}
