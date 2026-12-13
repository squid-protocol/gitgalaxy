package com.gitgalaxy.modernized.customer;

/** The outcome an update-customer request reports to its caller (GenApp's two-digit CA-RETURN-CODE). */
public enum ReturnCode {
    OK(0),
    /** The customer is not in the database (the VSAM copy is still updated). */
    NOT_IN_DATABASE(1),
    /** The CUSTOMER file could not be read for update. */
    FILE_READ_FAILED(81),
    /** The CUSTOMER file record could not be rewritten. */
    FILE_REWRITE_FAILED(82),
    /** The database update failed. */
    DATABASE_ERROR(90),
    /** The request is not an update-customer request. */
    UNKNOWN_REQUEST(99);

    public final int code;

    ReturnCode(int code) {
        this.code = code;
    }
}
