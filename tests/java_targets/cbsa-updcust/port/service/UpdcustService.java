package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.bank.AreaLayout;
import com.gitgalaxy.modernized.bank.BankTask;
import com.gitgalaxy.modernized.bank.CustomerFile;
import com.gitgalaxy.modernized.bank.Entry;
import com.gitgalaxy.modernized.bank.FileAnswer;
import com.gitgalaxy.modernized.bank.Text;
import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.customerupdate.CustomerUpdate;
import com.gitgalaxy.modernized.dto.contract.UpdcustDfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.OutputData;

import org.springframework.stereotype.Service;

/** UPDCUST: the service behind the customer screens that changes a customer's name or address. */
@Service
public class UpdcustService {

    private static final AreaLayout<UpdcustDfhcommarea> LAYOUT = AreaLayout.of(UpdcustDfhcommarea.class,
            UpdcustDfhcommarea::new, "commEye:4", "commScode:6", "commCustno:10", "commName:60", "commAddr:160",
            "commDob:#8", "commCreditScore:#3", "commCsReviewDate:#8", "commUpdSuccess:1", "commUpdFailCd:1");

    /** Up to the address: a caller may leave out the rest, which only the reply uses. */
    private static final int REQUEST_WIDTH = 240;

    private final CustomerFile file;
    /** The area the last task left. The equivalence harness reads it back by this name when it enters without a caller. */
    private Storage s_DFHCOMMAREA;
    private final Entry entry = new Entry("UPDCUST", this::runTask);

    public UpdcustService(CustomerFile file) {
        this.file = file;
    }

    public void runTask(CicsTask task) {
        s_DFHCOMMAREA = BankTask.serve(task, "UPDCUST", LAYOUT, REQUEST_WIDTH, this::update);
    }

    private void update(BankTask task, UpdcustDfhcommarea request) {
        request.setCommScode(Text.digits(BankTask.SORT_CODE, 6));
        CustomerUpdate.Outcome outcome = new CustomerUpdate(customers(task))
                .update(request.getCommCustno(), request.getCommName(), request.getCommAddr());
        request.setCommUpdSuccess(outcome.isStored() ? "Y" : "N");
        if (outcome.isStored()) {
            answer(request, outcome.customer());
        } else {
            request.setCommUpdFailCd(outcome.failure().code);
        }
    }

    private CustomerUpdate.Customers customers(BankTask task) {
        return new CustomerUpdate.Customers() {
            @Override
            public FileAnswer<OutputData> readForUpdate(String number) {
                return task.readCustomerForUpdate(file, number);
            }

            @Override
            public FileAnswer<OutputData> rewrite(OutputData customer) {
                return task.rewriteCustomer(file, customer);
            }
        };
    }

    private static void answer(UpdcustDfhcommarea reply, OutputData customer) {
        reply.setCommEye(customer.getCustomerEyecatcher());
        reply.setCommScode(Text.digits(customer.getId().getCustomerSortcode(), 6));
        reply.setCommCustno(Text.digits(customer.getId().getCustomerNumber(), 10));
        reply.setCommName(customer.getCustomerName());
        reply.setCommAddr(customer.getCustomerAddress());
        reply.setCommDob(customer.getCustomerDateOfBirth());
        reply.setCommCreditScore(customer.getCustomerCreditScore());
        reply.setCommCsReviewDate(customer.getCustomerCsReviewDate());
    }

    public UpdcustDfhcommarea handleLink(UpdcustDfhcommarea request) {
        return entry.link(request);
    }

    public UpdcustDfhcommarea handleLink(UpdcustDfhcommarea request, byte[] area) {
        return entry.link(request, area);
    }

    /** The bytes the last {@code handleLink} with bytes left in the COMMAREA (null: none). */
    public byte[] lastLinkBytes() {
        return entry.lastLinkBytes();
    }
}
