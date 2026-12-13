package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.customer.CustomerUpdateFrontEnd;
import com.gitgalaxy.modernized.dto.contract.Lgucus01Dfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import java.nio.charset.Charset;
import org.springframework.stereotype.Service;

/**
 * GenApp's update-customer front end (CICS program LGUCUS01), LINKed with the LGCMAREA COMMAREA. The rules are
 * customer.CustomerUpdateFrontEnd's; this class is its CICS entry, and LINKs the customer service (LGUCDB01).
 *
 * <p>Target design (proto/java-like, tests/java_targets/genapp-lgucus01): written by hand from the COBOL and proved
 * against the same equivalence case as the rule-based port.
 */
@Service
public class Lgucus01Service {

    static final String PROGRAM = "LGUCUS01";
    static final String CUSTOMER_SERVICE = "LGUCDB01";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());

    private byte[] lastLinkBytes;

    /** One task of the program: the request its COMMAREA carries, checked and passed on. */
    public void runTask(CicsTask task) {
        boolean truncBinary = Cobol.swapTruncBinary(true);  // the program's compile options: TRUNC(STD), NUMPROC(NOPFD)
        boolean numprocPfd = Cobol.swapNumprocPfd(false);
        try {
            CustomerCommarea request = CustomerCommarea.bind(task, Lgucus01Dfhcommarea.class, CS);
            GenappTask cics = new GenappTask(task, CS, PROGRAM, request.binding());
            try {
                request.binding().run(() -> {
                    if (request.binding().calen() == 0) {
                        cics.reportIncident(" NO COMMAREA RECEIVED");
                        throw cics.abend("LGCA");
                    }
                    new CustomerUpdateFrontEnd(r -> updateCustomer(cics, request)).handle(request);
                });
                cics.returnToCaller();
            } catch (TaskEnded e) {
                // the task ended (an abend here or in a program LINKed)
            }
        } finally {
            Cobol.swapTruncBinary(truncBinary);
            Cobol.swapNumprocPfd(numprocPfd);
        }
    }

    /** LINK LGUCDB01 with the whole COMMAREA: it answers in it. */
    private static void updateCustomer(GenappTask cics, CustomerCommarea request) {
        Storage area = request.linkArea();
        Object dto = CustomerCommarea.toLgucdb01(area, CS);
        if (cics.link(CUSTOMER_SERVICE, dto, CustomerCommarea.LENGTH, area, a -> CustomerCommarea.fromDto(dto, a, CS))) {
            request.linkedBack(area);
        }
    }

    public Lgucus01Dfhcommarea handleLink(Lgucus01Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request);
        region.run(task, PROGRAM, this::runTask);
        return request;
    }

    public Lgucus01Dfhcommarea handleLink(Lgucus01Dfhcommarea request, byte[] area) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request, area);
        region.run(task, PROGRAM, this::runTask);
        byte[] left = task.linkAreaView();
        lastLinkBytes = task.linkAreaTaken() && left != null ? java.util.Arrays.copyOf(left, left.length) : null;
        return request;
    }

    /** The bytes the last byte-carrying handleLink left in the COMMAREA (null: it took none). */
    public byte[] lastLinkBytes() {
        return DetCics.copyBytes(lastLinkBytes);
    }
}
