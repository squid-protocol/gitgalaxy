package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.dto.contract.LgstsqDfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgdpvs01Dfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.entity.vsam.WfPolicyInfo;
import com.gitgalaxy.modernized.entity.vsam.WfPolicyInfoKey;
import com.gitgalaxy.modernized.errorlog.CaErrorMsg;
import com.gitgalaxy.modernized.errorlog.Lgdpvs01ErrorMsg;
import com.gitgalaxy.modernized.policy.PolicyKey;
import com.gitgalaxy.modernized.repository.vsam.WfPolicyInfoRepository;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.Map;
import org.springframework.stereotype.Service;

/**
 * GenApp's policy-file delete (CICS program LGDPVS01), LINKed with the LGCMAREA COMMAREA: the record of the request's
 * key (policy.PolicyKey) is deleted from the KSDSPOLY file. A failed delete answers return code 81, logs an incident
 * (errorlog.Lgdpvs01ErrorMsg, then errorlog.CaErrorMsg) and returns; the task is not abended.
 */
@Service
public class Lgdpvs01Service {

    static final String PROGRAM = "LGDPVS01";
    static final String FILE = "KSDSPOLY";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final int COMMAREA_LENGTH = 32500;
    private static final long ABSTIME_DIGITS = 100_000_000L;

    private final WfPolicyInfoRepository records;
    private byte[] lastLinkBytes;

    public Lgdpvs01Service(WfPolicyInfoRepository records) {
        this.records = records;
    }

    /** The rule of the program, over its two ports. */
    static final class PolicyDelete {

        /** The request's key and the policy file. */
        interface Policies {
            PolicyKey key();

            /** Deletes the record of that key; the command's RESP and RESP2. */
            Response delete(PolicyKey key);
        }

        /** What a failed delete does. */
        interface Failure {
            void answer(String returnCode);

            void report(Response response);
        }

        record Response(long resp, long resp2) {
        }

        static void run(Policies policies, Failure failure) {
            Response response = policies.delete(policies.key());
            if (response.resp() != 0) {
                failure.answer("81");
                failure.report(response);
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
                request.binding.run(() -> PolicyDelete.run(request, request));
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
    private final class Request implements PolicyDelete.Policies, PolicyDelete.Failure {
        private final CicsTask task;
        private final Storage area = blankCommarea();
        private final Field requestId = Field.alphanumeric(area, 0, 6, false);
        private final Field returnCode = Field.zoned(area, 6, 2, 0, false, false, false);
        private final Field customerNumber = Field.zoned(area, 8, 10, 0, false, false, false);
        private final Field policyNumber = Field.zoned(area, 18, 10, 0, false, false, false);
        private final CommareaBinding binding;

        Request(CicsTask task) {
            this.task = task;
            this.binding = CommareaBinding.of(task, area, CS)
                    .typed(Lgdpvs01Dfhcommarea.class, COMMAREA_LENGTH, Lgdpvs01Service::write, Lgdpvs01Service::read)
                    .bind();
        }

        /** The policy's type is the fourth character of CA-REQUEST-ID. */
        @Override
        public PolicyKey key() {
            return new PolicyKey(Cobol.moveText(requestId.ref(4, Integer.valueOf(1)), 1, CS),
                    Cobol.moveText(customerNumber, 10, CS), Cobol.moveText(policyNumber, 10, CS));
        }

        /** DELETE FILE('KSDSPOLY') RIDFLD(WF-Policy-Key) KEYLENGTH(21). */
        @Override
        public PolicyDelete.Response delete(PolicyKey key) {
            byte[] id = key.toBytes(CS);
            int resp = task.delete(FILE, store().exists(id), () -> store().remove(id));
            return new PolicyDelete.Response(resp, task.resp2());
        }

        private DetCics.Store<WfPolicyInfo> store() {
            if (CicsTask.undefinableFile(FILE) || task.undefinedInRegion(FILE)) {
                return DetCics.Store.undefined(CS);
            }
            return new DetCics.Store<WfPolicyInfo>(records::findAll, e -> e.toRecord(CS),
                    b -> WfPolicyInfo.fromRecord(b, CS), e -> task.write(FILE, () -> records.save(e)),
                    e -> task.write(FILE, () -> records.delete(e)), 0, 21, CS)
                    .withFindById(record -> records.findById(id(record)))
                    .withLengths(CicsTask.recordLengths("WfPolicyInfo"));
        }

        @Override
        public void answer(String code) {
            Cobol.move(code, returnCode, CS);
        }

        @Override
        public void report(PolicyDelete.Response response) {
            // ABSTIME is kept in a PIC S9(8) COMP item: TRUNC(STD) leaves its last eight digits (a 1900 date)
            long now = task.asktime() % ABSTIME_DIGITS;
            Lgdpvs01ErrorMsg message = new Lgdpvs01ErrorMsg(CicsTask.formatDate(now, "MMDDYYYY", ""),
                    CicsTask.formatTime(now, ""), new Lgdpvs01ErrorMsg.Variable(
                            Cobol.moveText(policyNumber, 10, CS), Cobol.moveText(customerNumber, 10, CS),
                            response.resp(), response.resp2()));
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

    /** The file's identifier of a record: the three parts of its key. */
    private static WfPolicyInfoKey id(byte[] record) {
        Storage storage = Storage.of(record);
        WfPolicyInfoKey key = new WfPolicyInfoKey();
        key.setWfRequestId(Cobol.text(Field.alphanumeric(storage, 0, 1, false), CS));
        key.setWfCustomerNum(Cobol.text(Field.alphanumeric(storage, 1, 10, false), CS));
        key.setWfPolicyNum(Cobol.text(Field.alphanumeric(storage, 11, 10, false), CS));
        return key;
    }

    private static void write(Lgdpvs01Dfhcommarea dto, Storage area) {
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

    private static void read(Lgdpvs01Dfhcommarea dto, Storage area) {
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

    public Lgdpvs01Dfhcommarea handleLink(Lgdpvs01Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request);
        region.run(task, PROGRAM, this::runTask);
        return request;
    }

    public Lgdpvs01Dfhcommarea handleLink(Lgdpvs01Dfhcommarea request, byte[] area) {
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
