package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.customer.CustomerFileUpdate;
import com.gitgalaxy.modernized.customer.CustomerFileUpdate.Response;
import com.gitgalaxy.modernized.customer.UpdateRequest;
import com.gitgalaxy.modernized.dto.contract.Lgucvs01Dfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CaCustomerNum;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.repository.vsam.CaCustomerNumRepository;
import java.nio.charset.Charset;
import org.springframework.stereotype.Service;

/**
 * GenApp's customer-file update (CICS program LGUCVS01), LINKed with the LGCMAREA COMMAREA's first 225 bytes: the
 * CUSTOMER file (KSDSCUST) record of the customer is replaced by the request's. The rules are
 * customer.CustomerFileUpdate's; a failed step abends the task (LGV1: the read, LGV2: the rewrite).
 */
@Service
public class Lgucvs01Service {

    static final String PROGRAM = "LGUCVS01";
    static final String FILE = "KSDSCUST";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final int INTO_AREA = 1024;
    private static final int LENGERR = 22;

    private final CaCustomerNumRepository records;
    private byte[] lastLinkBytes;

    public Lgucvs01Service(CaCustomerNumRepository records) {
        this.records = records;
    }

    /** One task of the program: the request's customer record written to the file. */
    public void runTask(CicsTask task) {
        boolean truncBinary = Cobol.swapTruncBinary(true);  // TRUNC(STD), NUMPROC(NOPFD)
        boolean numprocPfd = Cobol.swapNumprocPfd(false);
        try {
            CustomerCommarea request = CustomerCommarea.bind(task, Lgucvs01Dfhcommarea.class, CS);
            GenappTask cics = new GenappTask(task, CS, PROGRAM, request.binding());
            try {
                request.binding().run(() -> {
                    String cnum = new String(request.numberBytes(), CS);
                    CustomerFileUpdate update = new CustomerFileUpdate(new CustomerFile(task, request),
                            r -> cics.reportIncident(" CNUM=" + cnum + " Re-write  KSDSCUST " + " RESP="
                                    + GenappTask.signed5(r.resp()) + " RESP2=" + GenappTask.signed5(r.resp2())));
                    try {
                        update.update(request);
                    } catch (CustomerFileUpdate.Failed f) {
                        throw cics.abend(f.step == CustomerFileUpdate.Step.READ ? "LGV1" : "LGV2");
                    }
                });
                cics.returnToCaller();
            } catch (TaskEnded e) {
                // the task ended
            }
        } finally {
            Cobol.swapTruncBinary(truncBinary);
            Cobol.swapNumprocPfd(numprocPfd);
        }
    }

    /** KSDSCUST through CICS file control. */
    private final class CustomerFile implements CustomerFileUpdate.CustomerFile {
        private final CicsTask task;
        private final CustomerCommarea request;
        private DetCics.Store<CaCustomerNum> store;

        CustomerFile(CicsTask task, CustomerCommarea request) {
            this.task = task;
            this.request = request;
        }

        /** READ UPDATE INTO a 1024-byte area, at most EIBCALEN bytes of it (a longer record: LENGERR). */
        @Override
        public Response readForUpdate(long customerNumber) {
            byte[] key = request.numberBytes();
            CicsTask.FileRead<byte[]> read = task.readForUpdate(FILE, () -> store().find(key));
            if (read.record() == null) {
                return new Response(read.resp(), read.resp2());
            }
            Field into = Field.alphanumeric(new Storage(INTO_AREA), 0, INTO_AREA, false);
            int resp = DetCics.readInto(into, read.record(), request.binding().calen(), true);
            return new Response(resp, resp == LENGERR ? 11 : 0);
        }

        @Override
        public Response rewrite(UpdateRequest ignored) {
            int resp = task.rewrite(FILE, () -> store().store(request.fileRecord()));
            return new Response(resp, task.resp2());
        }

        private DetCics.Store<CaCustomerNum> store() {
            if (CicsTask.undefinableFile(FILE) || task.undefinedInRegion(FILE)) {
                return DetCics.Store.undefined(CS);
            }
            if (store == null) {
                store = new DetCics.Store<CaCustomerNum>(records::findAll, e -> e.toRecord(CS),
                        b -> CaCustomerNum.fromRecord(b, CS), e -> task.write(FILE, () -> records.save(e)),
                        e -> task.write(FILE, () -> records.delete(e)), 0, 10, CS)
                        .withFindById(rec -> records.findById(key(rec)))
                        .withLengths(CicsTask.recordLengths("CaCustomerNum"));
            }
            return store;
        }

        private Long key(byte[] rec) {
            return Cobol.num(Field.zoned(Storage.of(rec), 0, 10, 0, false, false, false), CS).longValue();
        }
    }

    public Lgucvs01Dfhcommarea handleLink(Lgucvs01Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request);
        region.run(task, PROGRAM, this::runTask);
        return request;
    }

    public Lgucvs01Dfhcommarea handleLink(Lgucvs01Dfhcommarea request, byte[] area) {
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
