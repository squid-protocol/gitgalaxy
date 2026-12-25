package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.dto.contract.LgstsqDfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgacvs01Dfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CaCustomerNum;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.errorlog.CaErrorMsg;
import com.gitgalaxy.modernized.errorlog.Lgacvs01ErrorMsg;
import com.gitgalaxy.modernized.repository.vsam.CaCustomerNumRepository;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.Map;
import org.springframework.stereotype.Service;

/**
 * GenApp's customer-file add (CICS program LGACVS01), LINKed with the LGCMAREA COMMAREA: the request's customer
 * record is written to the CUSTOMER file (KSDSCUST). A failed write answers return code 80, logs an incident
 * (errorlog.Lgacvs01ErrorMsg, then errorlog.CaErrorMsg) and abends the task (LGV0).
 */
@Service
public class Lgacvs01Service {

    static final String PROGRAM = "LGACVS01";
    static final String FILE = "KSDSCUST";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final int COMMAREA_LENGTH = 32500;
    private static final int RECORD_LENGTH = 225;
    private static final long ABSTIME_DIGITS = 100_000_000L;

    private final CaCustomerNumRepository records;
    private byte[] lastLinkBytes;

    public Lgacvs01Service(CaCustomerNumRepository records) {
        this.records = records;
    }

    /** The rule of the program, over its two ports. */
    static final class CustomerFileAdd {

        /** The CUSTOMER file and the request's customer. */
        interface Customers {
            /** Writes the request's record; the command's RESP and RESP2. */
            Response add();
        }

        /** What a failed add does. */
        interface Failure {
            void answer(String returnCode);

            void report(Response response);

            /** Ends the task; returns only by throwing. */
            RuntimeException abend(String code);
        }

        record Response(long resp, long resp2) {
        }

        static void run(Customers customers, Failure failure) {
            Response response = customers.add();
            if (response.resp() != 0) {
                failure.answer("80");
                failure.report(response);
                throw failure.abend("LGV0");
            }
        }
    }

    /** One task of the program. */
    public void runTask(CicsTask task) {
        boolean truncBinary = Cobol.swapTruncBinary(true);  // TRUNC(STD), NUMPROC(NOPFD)
        boolean numprocPfd = Cobol.swapNumprocPfd(false);
        try {
            Request request = new Request(task);
            try {
                request.binding.run(() -> CustomerFileAdd.run(request, request));
                if (!task.ended()) {
                    request.binding.toCaller();
                    task.returnTransid(null, null);
                }
            } catch (TaskEnded e) {
                // the task ended
            }
        } finally {
            Cobol.swapTruncBinary(truncBinary);
            Cobol.swapNumprocPfd(numprocPfd);
        }
    }

    /** One task's COMMAREA and EXEC CICS commands: the byte boundary of the rule. */
    private final class Request implements CustomerFileAdd.Customers, CustomerFileAdd.Failure {
        private final CicsTask task;
        private final Storage area = blankCommarea();
        private final Field returnCode = Field.zoned(area, 6, 2, 0, false, false, false);
        private final Field customerNumber = Field.zoned(area, 8, 10, 0, false, false, false);
        private final CommareaBinding binding;

        Request(CicsTask task) {
            this.task = task;
            this.binding = CommareaBinding.of(task, area, CS)
                    .typed(Lgacvs01Dfhcommarea.class, COMMAREA_LENGTH, Lgacvs01Service::write, Lgacvs01Service::read)
                    .bind();
        }

        /** WRITE FILE('KSDSCUST') FROM(CA-Customer-Num) LENGTH(225) KEYLENGTH(10). */
        @Override
        public CustomerFileAdd.Response add() {
            byte[] key = DetCics.bytes(customerNumber);
            int resp = task.write(FILE, store().exists(key),
                    () -> store().store(DetCics.bytes(customerNumber, RECORD_LENGTH)));
            return new CustomerFileAdd.Response(resp, task.resp2());
        }

        private DetCics.Store<CaCustomerNum> store() {
            if (CicsTask.undefinableFile(FILE) || task.undefinedInRegion(FILE)) {
                return DetCics.Store.undefined(CS);
            }
            return new DetCics.Store<CaCustomerNum>(records::findAll, e -> e.toRecord(CS),
                    b -> CaCustomerNum.fromRecord(b, CS), e -> task.write(FILE, () -> records.save(e)),
                    e -> task.write(FILE, () -> records.delete(e)), 0, 10, CS)
                    .withFindById(record -> records.findById(key(record)))
                    .withLengths(CicsTask.recordLengths("CaCustomerNum"));
        }

        @Override
        public void answer(String code) {
            Cobol.move(code, returnCode, CS);
        }

        @Override
        public void report(CustomerFileAdd.Response response) {
            // ABSTIME is kept in a PIC S9(8) COMP item: TRUNC(STD) leaves its last eight digits (a 1900 date)
            long now = task.asktime() % ABSTIME_DIGITS;
            Lgacvs01ErrorMsg message = new Lgacvs01ErrorMsg(CicsTask.formatDate(now, "MMDDYYYY", ""),
                    CicsTask.formatTime(now, ""), new Lgacvs01ErrorMsg.Variable(
                            Cobol.moveText(customerNumber, 10, CS), response.resp(), response.resp2()));
            log(message.line().getBytes(CS));
            if (binding.calen() > 0) {
                log(CaErrorMsg.of(area.bytes, binding.calen()).toBytes(CS));
            }
        }

        /** LINK PROGRAM('LGSTSQ') COMMAREA(message) LENGTH(its length). */
        private void log(byte[] message) {
            Storage linked = Cobol.commarea(Field.group(Storage.of(message), 0, message.length),
                    Math.max(90, message.length));
            LgstsqDfhcommarea dto = new LgstsqDfhcommarea();
            dto.setCommaData(Cobol.text(Field.alphanumeric(linked, 0, 90, false), CS));
            String resp = task.link("LGSTSQ", dto, message.length, linked.bytes);
            if (task.ended()) {
                throw ended();
            }
            if (DetCics.resp(resp) != 0) {
                // no HANDLE: CICS's default action for the condition
                DetCics.resolveCondition(Map.of(), task, DetCics.condition(DetCics.resp(resp)), Map.of(), this::ended);
            }
        }

        @Override
        public RuntimeException abend(String code) {
            task.abend(code);
            return ended();
        }

        /** The program ends by an abend: a LINKed one leaves its COMMAREA to its caller as it stands. */
        private TaskEnded ended() {
            return DetCics.abended(task, binding::toCaller, TaskEnded::new);
        }
    }

    /** The COMMAREA before the caller's is copied in: spaces, with zeros in its two numeric items. */
    private static Storage blankCommarea() {
        Storage area = new Storage(COMMAREA_LENGTH);
        Arrays.fill(area.bytes, " ".getBytes(CS)[0]);
        Arrays.fill(area.bytes, 6, 18, "0".getBytes(CS)[0]);
        return area;
    }

    private static Long key(byte[] record) {
        return Cobol.num(Field.zoned(Storage.of(record), 0, 10, 0, false, false, false), CS).longValue();
    }

    private static void write(Lgacvs01Dfhcommarea dto, Storage area) {
        if (dto == null) {
            return;
        }
        Cobol.move(dto.getCaRequestId() == null ? "" : dto.getCaRequestId(),
                Field.alphanumeric(area, 0, 6, false), CS);
        Cobol.move(number(dto.getCaReturnCode()), Field.zoned(area, 6, 2, 0, false, false, false), CS);
        Cobol.move(number(dto.getCaCustomerNum()), Field.zoned(area, 8, 10, 0, false, false, false), CS);
        Cobol.move(dto.getCaRequestSpecific() == null ? "" : dto.getCaRequestSpecific(),
                Field.alphanumeric(area, 18, COMMAREA_LENGTH - 18, false), CS);
    }

    private static void read(Lgacvs01Dfhcommarea dto, Storage area) {
        dto.setCaRequestId(Cobol.text(Field.alphanumeric(area, 0, 6, false), CS));
        dto.setCaReturnCode(Cobol.num(Field.zoned(area, 6, 2, 0, false, false, false), CS).intValue());
        dto.setCaCustomerNum(Cobol.num(Field.zoned(area, 8, 10, 0, false, false, false), CS).longValue());
        dto.setCaRequestSpecific(Cobol.text(Field.alphanumeric(area, 18, COMMAREA_LENGTH - 18, false), CS));
    }

    private static BigDecimal number(Number value) {
        return value == null ? BigDecimal.ZERO : new BigDecimal(value.toString());
    }

    /** The task ended (an abend): unwinds the program. */
    private static final class TaskEnded extends RuntimeException {
        private static final long serialVersionUID = 1L;
    }

    public Lgacvs01Dfhcommarea handleLink(Lgacvs01Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request);
        region.run(task, PROGRAM, this::runTask);
        return request;
    }

    public Lgacvs01Dfhcommarea handleLink(Lgacvs01Dfhcommarea request, byte[] area) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request, area);
        region.run(task, PROGRAM, this::runTask);
        byte[] left = task.linkAreaView();
        lastLinkBytes = task.linkAreaTaken() && left != null ? Arrays.copyOf(left, left.length) : null;
        return request;
    }

    /** The bytes the last byte-carrying handleLink left in the COMMAREA (null: it took none). */
    public byte[] lastLinkBytes() {
        return DetCics.copyBytes(lastLinkBytes);
    }
}
