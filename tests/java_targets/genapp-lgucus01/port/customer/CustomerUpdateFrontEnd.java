package com.gitgalaxy.modernized.customer;

/**
 * GenApp's update-customer front end (LGUCUS01): accepts only update-customer requests and hands them to the
 * customer service.
 */
public final class CustomerUpdateFrontEnd {

    /** The service that applies the update (LGUCDB01, reached by LINK). */
    public interface CustomerService {
        void update(UpdateRequest request);
    }

    private final CustomerService service;

    public CustomerUpdateFrontEnd(CustomerService service) {
        this.service = service;
    }

    public void handle(UpdateRequest request) {
        request.setReturnCode(ReturnCode.OK);
        request.clearPolicyCount();
        if (!UpdateRequest.UPDATE_CUSTOMER.equals(request.requestId())) {
            request.setReturnCode(ReturnCode.UNKNOWN_REQUEST);
            return;
        }
        service.update(request);
    }
}
