package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.dto.contract.LgstsqDfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgapvs01Dfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.entity.vsam.WfPolicyInfo;
import com.gitgalaxy.modernized.entity.vsam.WfPolicyInfoKey;
import com.gitgalaxy.modernized.errorlog.CaErrorMsg;
import com.gitgalaxy.modernized.errorlog.Lgapvs01ErrorMsg;
import com.gitgalaxy.modernized.policy.PolicyInfo;
import com.gitgalaxy.modernized.policy.PolicyKey;
import com.gitgalaxy.modernized.repository.vsam.WfPolicyInfoRepository;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.Map;
import org.springframework.stereotype.Service;

/**
 * GenApp's policy-file add (CICS program LGAPVS01), LINKed with the LGCMAREA COMMAREA: the request's policy
 * (policy.PolicyInfo) is written to the KSDSPOLY file. A failed write answers return code 80, logs an incident
 * (errorlog.Lgapvs01ErrorMsg, then errorlog.CaErrorMsg) and returns; the task is not abended.
 */
@Service
public class Lgapvs01Service {

    static final String PROGRAM = "LGAPVS01";
    static final String FILE = "KSDSPOLY";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final int COMMAREA_LENGTH = 32500;
    private static final long ABSTIME_DIGITS = 100_000_000L;

    private final WfPolicyInfoRepository records;
    private byte[] lastLinkBytes;

    public Lgapvs01Service(WfPolicyInfoRepository records) {
        this.records = records;
    }

    /** The rule of the program, over its two ports. */
    static final class PolicyAdd {

        /** The request's policy and the policy file. */
        interface Policies {
            PolicyKey key();

            PolicyInfo.CommercialData commercial();

            PolicyInfo.EndowmentData endowment();

            PolicyInfo.HouseData house();

            PolicyInfo.MotorData motor();

            /** Writes the policy's record; the command's RESP and RESP2. */
            Response add(PolicyInfo policy);
        }

        /** What a failed add does. */
        interface Failure {
            void answer(String returnCode);

            void report(Response response);
        }

        record Response(long resp, long resp2) {
        }

        static void run(Policies policies, Failure failure) {
            PolicyKey key = policies.key();
            PolicyInfo.PolicyData data = switch (key.requestId()) {
                case "C" -> policies.commercial();
                case "E" -> policies.endowment();
                case "H" -> policies.house();
                case "M" -> policies.motor();
                default -> new PolicyInfo.NoData();
            };
            Response response = policies.add(new PolicyInfo(key, data));
            if (response.resp() != 0) {
                failure.answer("80");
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
                request.binding.run(() -> PolicyAdd.run(request, request));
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
    private final class Request implements PolicyAdd.Policies, PolicyAdd.Failure {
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
                    .typed(Lgapvs01Dfhcommarea.class, COMMAREA_LENGTH, Lgapvs01Service::write, Lgapvs01Service::read)
                    .bind();
        }

        /** The policy's type is the fourth character of CA-REQUEST-ID. */
        @Override
        public PolicyKey key() {
            return new PolicyKey(Cobol.moveText(requestId.ref(4, Integer.valueOf(1)), 1, CS),
                    Cobol.moveText(customerNumber, 10, CS), Cobol.moveText(policyNumber, 10, CS));
        }

        @Override
        public PolicyInfo.CommercialData commercial() {
            // CA-B-Postcode, CA-B-Status, and the first 31 bytes of CA-B-Customer
            return new PolicyInfo.CommercialData(text(355, 8), digits(943, 4), text(385, 31));
        }

        @Override
        public PolicyInfo.EndowmentData endowment() {
            // CA-E-LIFE-ASSURED is 31 bytes, the record's is 30
            return new PolicyInfo.EndowmentData(text(100, 1), text(101, 1), text(102, 1), text(103, 10),
                    text(121, 30));
        }

        @Override
        public PolicyInfo.HouseData house() {
            // CA-H-HOUSE-NAME is 20 bytes, the record's is 9
            return new PolicyInfo.HouseData(text(100, 15), digits(115, 3), digits(118, 8), text(150, 8),
                    text(126, 9));
        }

        @Override
        public PolicyInfo.MotorData motor() {
            return new PolicyInfo.MotorData(text(100, 15), text(115, 15), digits(130, 6), text(136, 7));
        }

        /** An alphanumeric item of the COMMAREA, byte for byte. */
        private String text(int offset, int length) {
            return new String(Field.alphanumeric(area, offset, length, false).raw(), CS);
        }

        /** MOVE of an unsigned zoned item of the COMMAREA to one of the same picture: the characters stored. */
        private String digits(int offset, int length) {
            Storage moved = new Storage(length);
            Cobol.move(Field.zoned(area, offset, length, 0, false, false, false),
                    Field.zoned(moved, 0, length, 0, false, false, false), CS);
            return new String(moved.bytes, CS);
        }

        /** WRITE FILE('KSDSPOLY') FROM(WF-Policy-Info) LENGTH(64) RIDFLD(WF-Policy-Key) KEYLENGTH(21). */
        @Override
        public PolicyAdd.Response add(PolicyInfo policy) {
            byte[] record = policy.toBytes(CS);
            int resp = task.write(FILE, store().exists(policy.policyKey().toBytes(CS)), () -> store().store(record));
            return new PolicyAdd.Response(resp, task.resp2());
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
        public void report(PolicyAdd.Response response) {
            // ABSTIME is kept in a PIC S9(8) COMP item: TRUNC(STD) leaves its last eight digits (a 1900 date)
            long now = task.asktime() % ABSTIME_DIGITS;
            Lgapvs01ErrorMsg message = new Lgapvs01ErrorMsg(CicsTask.formatDate(now, "MMDDYYYY", ""),
                    CicsTask.formatTime(now, ""), new Lgapvs01ErrorMsg.Variable(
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

    private static void write(Lgapvs01Dfhcommarea dto, Storage area) {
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

    private static void read(Lgapvs01Dfhcommarea dto, Storage area) {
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

    public Lgapvs01Dfhcommarea handleLink(Lgapvs01Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request);
        region.run(task, PROGRAM, this::runTask);
        return request;
    }

    public Lgapvs01Dfhcommarea handleLink(Lgapvs01Dfhcommarea request, byte[] area) {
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
