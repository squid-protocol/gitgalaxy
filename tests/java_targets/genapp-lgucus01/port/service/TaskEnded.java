package com.gitgalaxy.modernized.service;

/** The task (or this program's part of it) ended: RETURN, or an abend. Nothing of the program runs after it. */
final class TaskEnded extends RuntimeException {
    private static final long serialVersionUID = 1L;

    TaskEnded() {
        super(null, null, false, false);
    }
}
