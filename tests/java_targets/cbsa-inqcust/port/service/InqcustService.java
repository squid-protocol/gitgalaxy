package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.customer.CustomerInquiry;
import com.gitgalaxy.modernized.customer.InquiryStatus;
import com.gitgalaxy.modernized.dto.contract.InqcustDfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.repository.vsam.OutputDataRepository;
import java.nio.charset.Charset;
import org.springframework.stereotype.Service;

/**
 * CBSA's inquire-customer service (CICS program INQCUST), LINKed by the branch screens and by the account services
 * with the INQCUST COMMAREA: the customer whose number it carries, a random customer (number 0) or the last one
 * (all nines). The rules are customer.CustomerInquiry's; this class is its CICS entry.
 *
 * <p>Target design (proto/java-like, tests/java_targets/cbsa-inqcust): written by hand from the COBOL and proved
 * against the same equivalence case as the rule-based port.
 */
@Service
public class InqcustService {

    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());

    /** The branch this region serves (CBSA copybook SORTCODE): a request's own sort code is not used. */
    static final int BRANCH_SORT_CODE = 987654;

    private final OutputDataRepository customerTable;
    private byte[] lastLinkBytes;

    public InqcustService(OutputDataRepository customerTable) {
        this.customerTable = customerTable;
    }

    /** One task of the program: the inquiry its COMMAREA asks for, answered in the COMMAREA. */
    public void runTask(CicsTask task) {
        boolean truncBinary = Cobol.swapTruncBinary(true);  // the program's compile options: TRUNC(OPT), NUMPROC(NOPFD)
        boolean truncOpt = Cobol.swapTruncOpt(true);
        boolean numprocPfd = Cobol.swapNumprocPfd(false);
        InqcustCommarea commarea = null;
        try {
            commarea = InqcustCommarea.bind(task, CS);
            InqcustCics cics = new InqcustCics(task, CS, customerTable);
            InquiryStatus status = new InquiryStatus();
            task.handleAbend(InqcustCics.ABEND_EXIT);
            try {
                try {
                    CustomerInquiry.Result result = new CustomerInquiry(cics, cics, cics)
                            .inquire(BRANCH_SORT_CODE, commarea.requestedNumber(), status);
                    commarea.answer(status, result.customer().orElse(null), result.clearNameAndAddress());
                } catch (InqcustCics.AbendExit e) {
                    takeAbendExit(cics, status);
                    commarea.flags(status);
                }
                commarea.toCaller();
                task.returnTransid(null, null);
            } catch (InqcustCics.TaskEnded e) {
                commarea.flags(status);
                if (task.level() > 1) {  // a LINKed program's COMMAREA is its caller's storage
                    commarea.toCaller();
                }
            }
        } finally {
            if (commarea != null) {
                commarea.close();
            }
            Cobol.swapTruncOpt(truncOpt);
            Cobol.swapTruncBinary(truncBinary);
            Cobol.swapNumprocPfd(numprocPfd);
        }
    }

    /** The abend exit, entered again by an abend it takes while its exit is still set. */
    private static void takeAbendExit(InqcustCics cics, InquiryStatus status) {
        while (true) {
            try {
                cics.abendExit(status);
                return;
            } catch (InqcustCics.AbendExit again) {
                // the exit's own abend came back to it
            }
        }
    }

    public InqcustDfhcommarea handleLink(InqcustDfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked("INQCUST", request);
        region.run(task, "INQCUST", this::runTask);
        return request;
    }

    public InqcustDfhcommarea handleLink(InqcustDfhcommarea request, byte[] area) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked("INQCUST", request, area);
        region.run(task, "INQCUST", this::runTask);
        byte[] left = task.linkAreaView();
        lastLinkBytes = task.linkAreaTaken() && left != null ? java.util.Arrays.copyOf(left, left.length) : null;
        return request;
    }

    /** The bytes the last byte-carrying handleLink left in the COMMAREA (null: it took none). */
    public byte[] lastLinkBytes() {
        return DetCics.copyBytes(lastLinkBytes);
    }
}
