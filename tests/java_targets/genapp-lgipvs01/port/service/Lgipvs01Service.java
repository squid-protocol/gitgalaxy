package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.dto.contract.Lgipvs01Dfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.entity.vsam.WfPolicyInfo;
import com.gitgalaxy.modernized.entity.vsam.WfPolicyInfoKey;
import com.gitgalaxy.modernized.policy.PolicyInquiryAnswer;
import com.gitgalaxy.modernized.policy.PolicyKey;
import com.gitgalaxy.modernized.repository.vsam.WfPolicyInfoRepository;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.Map;
import java.util.Optional;
import org.springframework.stereotype.Service;

/**
 * GenApp's policy key inquiry (CICS program LGIPVS01), from a terminal or by a distributed program link: the asker
 * names a policy type and a customer number, and the first policy of the KSDSPOLY file at or above them is answered
 * (policy.PolicyInquiryAnswer) if it has that type: on the screen for a terminal, in the COMMAREA for a caller.
 */
@Service
public class Lgipvs01Service {

    static final String PROGRAM = "LGIPVS01";
    static final String FILE = "KSDSPOLY";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final int COMMAREA_LENGTH = 32500;
    private static final int COMMAREA_DATA_LENGTH = 90;
    private static final int LINE_LENGTH = 80;
    private static final int RECORD_LENGTH = 64;

    private final WfPolicyInfoRepository policies;
    private byte[] lastAnswerBytes;

    public Lgipvs01Service(WfPolicyInfoRepository policies) {
        this.policies = policies;
    }

    /** The rule of the program, over its ports. */
    static final class PolicyKeyInquiry {

        /** Who asked, which decides how the input arrives and where the answer goes. */
        enum Caller { TERMINAL, PROGRAM }

        /** The question: who asked, and the key to search from (its type and customer; no policy number). */
        record Inquiry(Caller caller, PolicyKey from) {
        }

        /** The task's question and answer. */
        interface Session {
            Inquiry inquiry();

            void send(PolicyInquiryAnswer answer);

            void reply(PolicyInquiryAnswer answer);
        }

        interface PolicyFile {
            /** The key of the first policy at or above this type and customer; empty if the read fails. */
            Optional<PolicyKey> firstAtOrAbove(PolicyKey from);
        }

        static void run(Session session, PolicyFile file) {
            Inquiry inquiry = session.inquiry();
            PolicyInquiryAnswer answer = file.firstAtOrAbove(inquiry.from())
                    .filter(key -> key.requestId().equals(inquiry.from().requestId()))
                    .map(PolicyInquiryAnswer::found)
                    .orElseGet(PolicyInquiryAnswer::notFound);
            if (inquiry.caller() == Caller.TERMINAL) {
                session.send(answer);
            } else {
                session.reply(answer);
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
                request.binding.run(() -> PolicyKeyInquiry.run(request, request));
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
    private final class Request implements PolicyKeyInquiry.Session, PolicyKeyInquiry.PolicyFile {
        private final CicsTask task;
        private final Storage area = blankCommarea();
        private final CommareaBinding binding;

        Request(CicsTask task) {
            this.task = task;
            this.binding = CommareaBinding.of(task, area, CS)
                    .typed(Lgipvs01Dfhcommarea.class, COMMAREA_DATA_LENGTH, Lgipvs01Service::write,
                            Lgipvs01Service::read)
                    .bind();
        }

        @Override
        public PolicyKeyInquiry.Inquiry inquiry() {
            task.assignSysid();
            String startCode = task.assignStartcode();
            String invokingProgram = task.invokingProgram();
            if (startCode.startsWith("D") || !invokingProgram.isBlank()) {
                // COMMA-DATA, cut to the 80 bytes of WS-COMMAREA; the key is its first 11
                Storage typed = blank(LINE_LENGTH);
                System.arraycopy(area.bytes, 0, typed.bytes, 0, LINE_LENGTH);
                return new PolicyKeyInquiry.Inquiry(PolicyKeyInquiry.Caller.PROGRAM, from(typed, 10));
            }
            Storage line = blank(LINE_LENGTH - 1);  // WS-RECV: five bytes of transaction id, then the data
            CicsTask.Received received = task.receive(LINE_LENGTH, false);
            DetCics.received(Field.group(line, 0, LINE_LENGTH - 1), received.data(), CS);
            Storage typed = blank(LINE_LENGTH);
            System.arraycopy(line.bytes, 5, typed.bytes, 0, LINE_LENGTH - 6);
            return new PolicyKeyInquiry.Inquiry(PolicyKeyInquiry.Caller.TERMINAL,
                    from(typed, received.length() - 6));
        }

        /**
         * The type is the first character; the customer number is the `length` characters after it, moved to
         * PIC 9(10), so a shorter number gets leading zeros.
         */
        private PolicyKey from(Storage typed, int length) {
            Field text = Field.alphanumeric(typed, 0, LINE_LENGTH, false);
            Field customer = Field.zoned(blank(10), 0, 10, 0, false, false, false);
            Cobol.move(text.ref(2, Integer.valueOf(length)), customer, CS);
            return new PolicyKey(new String(typed.bytes, 0, 1, CS), Cobol.moveText(customer, 10, CS), "");
        }

        /** READ FILE('KSDSPOLY') INTO(CA-AREA) LENGTH(64) RIDFLD(type, customer) KEYLENGTH(11) GENERIC GTEQ. */
        @Override
        public Optional<PolicyKey> firstAtOrAbove(PolicyKey from) {
            Storage record = blank(RECORD_LENGTH);
            byte[] key = Arrays.copyOf(from.toBytes(CS), 11);
            CicsTask.FileRead<byte[]> read = task.readSearchEvent(FILE, key, false, RECORD_LENGTH, false,
                    () -> store().search(key, 11, true));
            int resp = read.resp();
            if (read.record() != null) {
                resp = DetCics.readInto(Field.group(record, 0, RECORD_LENGTH), read.record(), RECORD_LENGTH, false);
            }
            if (resp != 0) {
                return Optional.empty();
            }
            return Optional.of(new PolicyKey(new String(record.bytes, 0, 1, CS),
                    new String(record.bytes, 1, 10, CS), new String(record.bytes, 11, 10, CS)));
        }

        private DetCics.Store<WfPolicyInfo> store() {
            if (CicsTask.undefinableFile(FILE) || task.undefinedInRegion(FILE)) {
                return DetCics.Store.undefined(CS);
            }
            return new DetCics.Store<WfPolicyInfo>(policies::findAll, e -> e.toRecord(CS),
                    b -> WfPolicyInfo.fromRecord(b, CS), e -> task.write(FILE, () -> policies.save(e)),
                    e -> task.write(FILE, () -> policies.delete(e)), 0, 21, CS)
                    .withFindById(record -> policies.findById(id(record)))
                    .withLengths(CicsTask.recordLengths("WfPolicyInfo"));
        }

        /** SEND TEXT FROM(WRITE-MSG) LENGTH(80) WAIT ERASE FREEKB. */
        @Override
        public void send(PolicyInquiryAnswer answer) {
            String text = answer.text(CS);
            int[] planned = task.planned("SEND-TEXT", "-");
            if (planned[0] == 0) {
                task.sendText(text + " ".repeat(LINE_LENGTH - text.length()), LINE_LENGTH, "ERASE", "FREEKB", "WAIT");
            }
            check(planned[0]);
        }

        /** Spaces to COMMA-DATA, then the label and the key. */
        @Override
        public void reply(PolicyInquiryAnswer answer) {
            byte[] text = answer.text(CS).getBytes(CS);
            Arrays.fill(area.bytes, 0, COMMAREA_DATA_LENGTH, " ".getBytes(CS)[0]);
            System.arraycopy(text, 0, area.bytes, 0, text.length);
        }

        /** No HANDLE: CICS's default action for a condition. */
        private void check(int resp) {
            if (resp != 0) {
                DetCics.resolveCondition(Map.of(), task, DetCics.condition(resp), Map.of(), this::ended);
            }
        }

        /** The program ends by an abend: a LINKed one leaves its COMMAREA to its caller as it stands. */
        private TaskEnded ended() {
            return DetCics.abended(task, binding::toCaller, TaskEnded::new);
        }
    }

    private static Storage blank(int length) {
        Storage storage = new Storage(length);
        Arrays.fill(storage.bytes, " ".getBytes(CS)[0]);
        return storage;
    }

    /** The COMMAREA before the caller's is copied in: spaces for its 90 bytes, low values past them. */
    private static Storage blankCommarea() {
        Storage area = blank(COMMAREA_LENGTH);
        Arrays.fill(area.bytes, COMMAREA_DATA_LENGTH, COMMAREA_LENGTH, (byte) 0);
        return area;
    }

    private static WfPolicyInfoKey id(byte[] record) {
        WfPolicyInfoKey key = new WfPolicyInfoKey();
        key.setWfRequestId(new String(record, 0, 1, CS));
        key.setWfCustomerNum(new String(record, 1, 10, CS));
        key.setWfPolicyNum(new String(record, 11, 10, CS));
        return key;
    }

    private static void write(Lgipvs01Dfhcommarea dto, Storage area) {
        if (dto == null) {
            return;
        }
        Cobol.move(dto.getCommaDataText() == null ? "" : dto.getCommaDataText(),
                Field.alphanumeric(area, 0, 11, false), CS);
        Cobol.move(dto.getCommaDataKey() == null ? "" : dto.getCommaDataKey(),
                Field.alphanumeric(area, 11, 21, false), CS);
    }

    private static void read(Lgipvs01Dfhcommarea dto, Storage area) {
        dto.setCommaDataText(Cobol.text(Field.alphanumeric(area, 0, 11, false), CS));
        dto.setCommaDataKey(Cobol.text(Field.alphanumeric(area, 11, 21, false), CS));
    }

    /** The task ended (an abend): unwinds the program. */
    private static final class TaskEnded extends RuntimeException {
        private static final long serialVersionUID = 1L;
    }

    public Lgipvs01Dfhcommarea handleTransaction(String transid, Lgipvs01Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.transaction(transid, request);
        region.run(task, PROGRAM, this::runTask);
        return task.returned(Lgipvs01Dfhcommarea.class);
    }

    public Lgipvs01Dfhcommarea handleTransaction(String transid, Lgipvs01Dfhcommarea request, byte[] area) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.transaction(transid, request, area);
        region.run(task, PROGRAM, this::runTask);
        lastAnswerBytes = task.returnedBytes();
        return task.returned(Lgipvs01Dfhcommarea.class);
    }

    /** The bytes the last byte-carrying handleTransaction's RETURN passed on (a copy; null: none). */
    public byte[] lastAnswerBytes() {
        return DetCics.copyBytes(lastAnswerBytes);
    }
}
