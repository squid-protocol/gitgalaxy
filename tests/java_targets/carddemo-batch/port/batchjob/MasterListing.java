package com.gitgalaxy.modernized.batchjob;

/** Prints every record of one keyed file, in key order. */
public final class MasterListing {

    private final String openError;
    private final String readError;
    private final String closeError;
    private final int copies;

    /** {@code copies}: how many times each record is printed. */
    public MasterListing(String openError, String readError, String closeError, int copies) {
        this.openError = openError;
        this.readError = readError;
        this.closeError = closeError;
        this.copies = copies;
    }

    public void print(BatchStep step, BatchFile file) {
        step.require(file.openInput(), openError);
        for (String record = step.next(file, readError); record != null; record = step.next(file, readError)) {
            for (int copy = 0; copy < copies; copy++) {
                step.print(record);
            }
        }
        step.require(file.close(), closeError);
    }
}
