package com.gitgalaxy.modernized.customer;

/** An update-customer request as the programs of the chain share it: what is asked, and the outcome so far. */
public interface UpdateRequest {

    /** GenApp's request code for "update customer". */
    String UPDATE_CUSTOMER = "01UCUS";

    String requestId();

    long customerNumber();

    CustomerDetails details();

    void setReturnCode(ReturnCode code);

    /** An update reports no policies (the front end clears the count it may carry). */
    void clearPolicyCount();
}
