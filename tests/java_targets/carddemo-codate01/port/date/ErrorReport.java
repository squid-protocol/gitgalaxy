package com.gitgalaxy.modernized.date;

/**
 * The one error line of CODATE01 (its MQ-ERR-DISPLAY record): what is sent to the error queue and written to the
 * log. It keeps each field until something sets it again, so a later report can show an earlier step's values.
 */
public final class ErrorReport {

    private String step = "";
    private String message = "";
    private String queue = "";
    private int completionCode;
    private int reasonCode;

    /** The step that failed; only the RETRIEVE of the trigger message names one. */
    void step(String name) {
        step = name;
    }

    void outcome(DateInquiry.Completion completion) {
        completionCode = completion.code() % 100;
        reasonCode = completion.reason() % 100_000;
    }

    void failure(String what, String queueName) {
        message = what;
        queue = queueName;
    }

    void message(String what) {
        message = what;
    }

    /** The 113 fixed columns. */
    String line() {
        return String.format("%-25.25s  %-25.25s  %02d  %05d  %-48.48s",
                step, message, completionCode, reasonCode, queue);
    }
}
