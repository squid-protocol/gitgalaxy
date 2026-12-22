package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.dto.contract.LgstsqDfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgupvs01Dfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.entity.vsam.WfPolicyInfo;
import com.gitgalaxy.modernized.entity.vsam.WfPolicyInfoKey;
import com.gitgalaxy.modernized.errorlog.CaErrorMsg;
import com.gitgalaxy.modernized.errorlog.Lgupvs01ErrorMsg;
import com.gitgalaxy.modernized.policy.PolicyInfo;
import com.gitgalaxy.modernized.policy.PolicyKey;
import com.gitgalaxy.modernized.repository.vsam.WfPolicyInfoRepository;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.Map;
import org.springframework.stereotype.Service;

/**
 * GenApp's policy-file update (CICS program LGUPVS01), LINKed with the LGCMAREA COMMAREA: the request's policy
 * (policy.PolicyInfo) is read for update from the KSDSPOLY file and rewritten. A failed read answers return code 81
 * and abends LGV3, a failed rewrite answers 82 and abends LGV4; both log an incident (errorlog.Lgupvs01ErrorMsg,
 * then errorlog.CaErrorMsg) first.
 */
@Service
public class Lgupvs01Service {

    static final String PROGRAM = "LGUPVS01";
    static final String FILE = "KSDSPOLY";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final int COMMAREA_LENGTH = 32500;
    private static final long ABSTIME_DIGITS = 100_000_000L;
    private static final int INTO_LENGTH = 1024;  // WS-FileIn

    private final WfPolicyInfoRepository records;
    private byte[] lastLinkBytes;

    public Lgupvs01Service(WfPolicyInfoRepository records) {
        this.records = records;
    }

    /** The rule of the program, over its two ports. */
    static final class PolicyUpdate {

        /** The request's policy and the policy file. */
        interface Policies {
            PolicyKey key();

            PolicyInfo.CommercialData commercial();

            PolicyInfo.EndowmentData endowment();

            PolicyInfo.HouseData house();

            PolicyInfo.MotorData motor();

            /** Reads the policy's record and holds it; the command's RESP and RESP2. */
            Response readForUpdate(PolicyKey key);

            /** Replaces the held record; the command's RESP and RESP2. */
            Response rewrite(PolicyInfo policy);
        }

        /** What a failed command does. */
        interface Failure {
            void answer(String returnCode);

            void report(Response response);

            /** Ends the task; does not return. */
            void abend(String code);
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
            Response read = policies.readForUpdate(key);
            if (read.resp() != 0) {
                fail(failure, "81", "LGV3", read);
            }
            Response rewritten = policies.rewrite(new PolicyInfo(key, data));
            if (rewritten.resp() != 0) {
                fail(failure, "82", "LGV4", rewritten);
            }
        }

        private static void fail(Failure failure, String returnCode, String abendCode, Response response) {
            failure.answer(returnCode);
            failure.report(response);
            failure.abend(abendCode);
        }
    }

    /** One task of the program. */
    public void runTask(CicsTask task) {
        boolean truncBinary = Cobol.swapTruncBinary(true);  // TRUNC(STD), NUMPROC(NOPFD)
        boolean numprocPfd = Cobol.swapNumprocPfd(false);
        try {
            Request request = new Request(task);
            try {
                request.binding.run(() -> PolicyUpdate.run(request, request));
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
    private final class Request implements PolicyUpdate.Policies, PolicyUpdate.Failure {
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
                    .typed(Lgupvs01Dfhcommarea.class, COMMAREA_LENGTH, Lgupvs01Service::write, Lgupvs01Service::read)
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

        /**
         * READ FILE('KSDSPOLY') INTO(WS-FileIn) LENGTH(EIBCALEN) RIDFLD(WF-Policy-Key) KEYLENGTH(21) UPDATE. The
         * record read is not used; the LENGTH rules the runtime does not model still stop the task.
         */
        @Override
        public PolicyUpdate.Response readForUpdate(PolicyKey key) {
            byte[] id = key.toBytes(CS);
            CicsTask.FileRead<byte[]> read = task.readForUpdate(FILE, () -> store().find(id));
            int resp = read.resp();
            int resp2 = read.resp2();
            if (read.record() != null) {
                Field into = Field.alphanumeric(new Storage(INTO_LENGTH), 0, INTO_LENGTH, false);
                resp = DetCics.readInto(into, read.record(), binding.calen(), true);
                resp2 = resp == 22 ? 11 : 0;
            }
            return new PolicyUpdate.Response(resp, resp2);
        }

        /** REWRITE FILE('KSDSPOLY') FROM(WF-Policy-Info) LENGTH(64). */
        @Override
        public PolicyUpdate.Response rewrite(PolicyInfo policy) {
            byte[] record = policy.toBytes(CS);
            int resp = task.rewrite(FILE, () -> store().store(record));
            return new PolicyUpdate.Response(resp, task.resp2());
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
        public void report(PolicyUpdate.Response response) {
            // ABSTIME is kept in a PIC S9(8) COMP item: TRUNC(STD) leaves its last eight digits (a 1900 date)
            long now = task.asktime() % ABSTIME_DIGITS;
            Lgupvs01ErrorMsg message = new Lgupvs01ErrorMsg(CicsTask.formatDate(now, "MMDDYYYY", ""),
                    CicsTask.formatTime(now, ""), new Lgupvs01ErrorMsg.Variable(
                            "", Cobol.moveText(customerNumber, 10, CS),
                            response.resp(), response.resp2()));
            log(message.line().getBytes(CS));
            if (binding.calen() > 0) {
                log(CaErrorMsg.of(area.bytes, binding.calen()).toBytes(CS));
            }
        }

        /** ABEND ABCODE(code) NODUMP. */
        @Override
        public void abend(String code) {
            task.abend(code);
            throw ended();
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

    private static void write(Lgupvs01Dfhcommarea dto, Storage area) {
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

    private static void read(Lgupvs01Dfhcommarea dto, Storage area) {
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

    public Lgupvs01Dfhcommarea handleLink(Lgupvs01Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request);
        region.run(task, PROGRAM, this::runTask);
        return request;
    }

    public Lgupvs01Dfhcommarea handleLink(Lgupvs01Dfhcommarea request, byte[] area) {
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
