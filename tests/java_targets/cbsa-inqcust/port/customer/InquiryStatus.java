package com.gitgalaxy.modernized.customer;

/**
 * The outcome flags an inquiry reports to its caller: success, or the reason it failed. They are reported even when
 * the inquiry ends abnormally, so they change as the inquiry goes (a last-customer lookup can succeed before the read
 * that follows it fails).
 */
public final class InquiryStatus {

    /** Why an inquiry did not find a customer (the caller's INQCUST-INQ-FAIL-CD). */
    public enum Failure {
        NONE('0'),
        NOT_FOUND('1'),
        STORM_DRAIN('2'),
        LAST_CUSTOMER_UNKNOWN('9');

        public final char code;

        Failure(char code) {
            this.code = code;
        }
    }

    private boolean success;
    private Failure failure = Failure.NONE;

    /** A step succeeded; any failure reason an earlier step left stays reported. */
    public void succeeded() {
        success = true;
    }

    /** The customer was found: success, and no failure reason. */
    public void found() {
        success = true;
        failure = Failure.NONE;
    }

    public void failed(Failure why) {
        success = false;
        failure = why;
    }

    /** Reset at the start of an inquiry: not (yet) successful, no failure reason. */
    public void reset() {
        success = false;
        failure = Failure.NONE;
    }

    public boolean success() {
        return success;
    }

    public Failure failure() {
        return failure;
    }
}
