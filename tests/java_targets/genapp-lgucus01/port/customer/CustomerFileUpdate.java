package com.gitgalaxy.modernized.customer;

/**
 * Rewrites a customer's record on the CUSTOMER file (LGUCVS01) from the request: read it for update, then replace
 * it. Either step failing is reported and ends the update (Failed).
 */
public final class CustomerFileUpdate {

    /** A file command's response (RESP, RESP2). */
    public record Response(int resp, int resp2) {
        public boolean normal() {
            return resp == 0;
        }
    }

    /** The CUSTOMER file. */
    public interface CustomerFile {
        Response readForUpdate(long customerNumber);

        /** Replaces the record read for update with the request's. */
        Response rewrite(UpdateRequest request);
    }

    /** Where a file failure is reported. */
    public interface Incidents {
        void fileFailed(Response response);
    }

    /** The step that failed: the update ends there. */
    public enum Step { READ, REWRITE }

    public static final class Failed extends RuntimeException {
        public final Step step;

        Failed(Step step) {
            super("CUSTOMER file " + step, null, false, false);
            this.step = step;
        }
    }

    private final CustomerFile file;
    private final Incidents incidents;

    public CustomerFileUpdate(CustomerFile file, Incidents incidents) {
        this.file = file;
        this.incidents = incidents;
    }

    public void update(UpdateRequest request) {
        Response read = file.readForUpdate(request.customerNumber());
        if (!read.normal()) {
            fail(request, ReturnCode.FILE_READ_FAILED, read, Step.READ);
        }
        Response rewrite = file.rewrite(request);
        if (!rewrite.normal()) {
            fail(request, ReturnCode.FILE_REWRITE_FAILED, rewrite, Step.REWRITE);
        }
    }

    private void fail(UpdateRequest request, ReturnCode code, Response response, Step step) {
        request.setReturnCode(code);
        incidents.fileFailed(response);
        throw new Failed(step);
    }
}
