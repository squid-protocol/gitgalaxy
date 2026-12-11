package com.gitgalaxy.modernized.customer;

/** The customer file, as the inquiry uses it: keyed reads and a backwards browse from the end. */
public interface CustomerFile {

    /** How a file command ended, as far as the inquiry's rules tell them apart. */
    enum Status {
        NORMAL,
        NOT_FOUND,
        /** The file's owning system is unreachable: worth a retry after a pause. */
        SYSTEM_UNAVAILABLE,
        OTHER
    }

    /** A keyed read: its status, the file system's response codes (for incident reports), and the customer found. */
    record Read(Status status, int resp, int resp2, Customer customer) {}

    /** The record a backwards browse step returned: its status, and its customer number when NORMAL. */
    record Previous(Status status, long number) {}

    Read read(CustomerKey key);

    /** Positions a browse past the file's last record. */
    Status startBrowseAtEnd();

    /** The record before the browse position (the last record, on the first step). */
    Previous readPrevious();

    Status endBrowse();

    /** The pause before retrying a command whose file system was unavailable. */
    void pauseBeforeRetry();
}
