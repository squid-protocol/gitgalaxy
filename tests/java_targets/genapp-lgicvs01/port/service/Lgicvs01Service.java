package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Funcs;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.customer.CustomerNumberRange;
import com.gitgalaxy.modernized.customer.HighCustomerAnswer;
import com.gitgalaxy.modernized.dto.contract.Lgicvs01Dfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CaCustomerNum;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.repository.vsam.CaCustomerNumRepository;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.Map;
import org.springframework.stereotype.Service;

/**
 * GenApp's customer inquiry (CICS program LGICVS01), from a terminal or by LINK: the control queue GENACNTL names the
 * lowest and highest customer number, a number is drawn between them, and the first customer of the KSDSCUST file at or
 * above it is answered (customer.HighCustomerAnswer): on the screen for a terminal, in the COMMAREA for a caller.
 */
@Service
public class Lgicvs01Service {

    static final String PROGRAM = "LGICVS01";
    static final String FILE = "KSDSCUST";
    static final String QUEUE = "GENACNTL";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final Charset REGION = DetCics.region("IBM037");
    private static final int COMMAREA_LENGTH = 32500;
    private static final int LINE_LENGTH = 80;

    private final CaCustomerNumRepository records;
    private byte[] lastAnswerBytes;

    public Lgicvs01Service(CaCustomerNumRepository records) {
        this.records = records;
    }

    /** The rule of the program, over its ports. */
    static final class CustomerInquiry {

        static final String EYECATCHER = "**** GENAPP CNTL    ";
        static final String LOW_ITEM = "LOW CUSTOMER=";

        /** Who asked, which decides how the input arrives and where the answer goes. */
        enum Caller { TERMINAL, PROGRAM }

        /** The task's caller and answer. */
        interface Session {
            /** Asks how the task started, and takes the terminal's input if it came from one. */
            Caller caller();

            void send(HighCustomerAnswer answer);

            void reply(HighCustomerAnswer answer);
        }

        /** The control queue; each read leaves the item read in an area the next one writes over. */
        interface ControlQueue {
            void lock();

            /** Reads item 1; true when the response is normal. */
            boolean readFirst();

            /** Reads the next item; the command's RESP. */
            long readNext();

            boolean itemStartsWith(String label);

            BigDecimal lowOfItem();

            BigDecimal highOfItem();

            /** Writes the item over `length` bytes: spaces follow what is shorter. */
            void write(String item, int length);

            void unlock();
        }

        interface Customers {
            /** A number drawn between the two ends, as ten digits. */
            String drawFrom(CustomerNumberRange range);

            /** The number of the first customer at or above this one; the drawn number if the read fails. */
            String firstAtOrAbove(String number);
        }

        static void run(Session session, ControlQueue queue, Customers customers) {
            Caller caller = session.caller();
            CustomerNumberRange range = controlRange(queue);
            HighCustomerAnswer answer =
                    new HighCustomerAnswer(customers.firstAtOrAbove(customers.drawFrom(range)));
            if (caller == Caller.TERMINAL) {
                session.send(answer);
            } else {
                session.reply(answer);
            }
        }

        /** The range the queue names; the items it lacks are added to it. */
        private static CustomerNumberRange controlRange(ControlQueue queue) {
            BigDecimal low = CustomerNumberRange.FIRST_NUMBER;
            BigDecimal high = CustomerNumberRange.FIRST_NUMBER;
            boolean lacksEyecatcher = true;
            boolean lacksLow = true;
            boolean lacksHigh = true;
            queue.lock();
            if (queue.readFirst()) {
                lacksEyecatcher = false;
                long resp;
                do {
                    resp = queue.readNext();
                    if (resp == 0 && queue.itemStartsWith("LOW CUSTOMER")) {
                        low = queue.lowOfItem();
                        lacksLow = false;
                    }
                    if (resp == 0 && queue.itemStartsWith("HIGH CUSTOMER")) {
                        high = queue.highOfItem();
                        lacksHigh = false;
                    }
                } while (resp <= 0);
            }
            if (lacksEyecatcher) {
                queue.write(EYECATCHER, 20);
            }
            if (lacksLow) {
                queue.write(LOW_ITEM, 23);  // the number is not written: see README
            }
            if (lacksHigh) {
                queue.write(HighCustomerAnswer.LABEL, 24);
            }
            queue.unlock();
            return new CustomerNumberRange(low, high);
        }
    }

    /** One task of the program. */
    public void runTask(CicsTask task) {
        boolean truncBinary = Cobol.swapTruncBinary(true);  // TRUNC(STD), NUMPROC(NOPFD)
        boolean numprocPfd = Cobol.swapNumprocPfd(false);
        try {
            Request request = new Request(task);
            try {
                request.binding.run(() -> CustomerInquiry.run(request, request, request));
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
    private final class Request
            implements CustomerInquiry.Session, CustomerInquiry.ControlQueue, CustomerInquiry.Customers {
        private final CicsTask task;
        private final Storage area = blankCommarea();
        private final CommareaBinding binding;
        /** READ-MSG: an item shorter than the one before leaves the rest of it in place. */
        private final Storage item = blank(LINE_LENGTH);
        /** WRITE-MSG-HIGH, PIC 9(10). */
        private final Field number = Field.zoned(blank(10), 0, 10, 0, false, false, false);

        Request(CicsTask task) {
            this.task = task;
            this.binding = CommareaBinding.of(task, area, CS)
                    .typed(Lgicvs01Dfhcommarea.class, 84, Lgicvs01Service::write, Lgicvs01Service::read)
                    .bind();
        }

        @Override
        public CustomerInquiry.Caller caller() {
            task.assignSysid();
            String startCode = task.assignStartcode();
            String invokingProgram = task.invokingProgram();
            if (startCode.startsWith("D") || !invokingProgram.isBlank()) {
                return CustomerInquiry.Caller.PROGRAM;
            }
            task.receive(LINE_LENGTH, false);  // the input is taken and not used
            return CustomerInquiry.Caller.TERMINAL;
        }

        @Override
        public void lock() {
            int[] response = task.enqChecked("STSQ-NAME", false, Integer.valueOf(QUEUE.length()), null);
            check(response[0]);
        }

        @Override
        public boolean readFirst() {
            return take(task.readqTs(QUEUE, 1, LINE_LENGTH)) == 0;
        }

        @Override
        public long readNext() {
            return take(task.readqTsNext(QUEUE, LINE_LENGTH));
        }

        private long take(CicsTask.TsResult result) {
            if (result.data() != null) {
                DetCics.put(Field.alphanumeric(item, 0, LINE_LENGTH, false),
                        DetCics.fromRegion(result.data(), REGION, CS));
            }
            return DetCics.resp(result.resp());
        }

        @Override
        public boolean itemStartsWith(String label) {
            return new String(item.bytes, 0, label.length(), CS).equals(label);
        }

        /** READ-CUST-LOW: the ten digits after 13 characters. */
        @Override
        public BigDecimal lowOfItem() {
            return numberAt(13);
        }

        /** READ-CUST-HIGH: the ten digits after 14 characters. */
        @Override
        public BigDecimal highOfItem() {
            return numberAt(14);
        }

        /** MOVE of the item's PIC 9(10) to a PIC S9(10) work item. */
        private BigDecimal numberAt(int offset) {
            Field work = Field.zoned(blank(10), 0, 10, 0, true, false, false);
            Cobol.move(Field.zoned(item, offset, 10, 0, false, false, false), work, CS);
            return Cobol.num(work, CS);
        }

        /** WRITEQ TS QUEUE('GENACNTL') NOSUSPEND; its response is not tested. */
        @Override
        public void write(String line, int length) {
            byte[] from = line.getBytes(CS);
            Field field = Field.alphanumeric(Storage.of(from), 0, from.length, false);
            task.writeqTs(QUEUE, DetCics.toRegion(DetCics.padded(field, length, "WRITEQ TS", CS), CS, REGION));
        }

        /** DEQ: the runtime's does nothing. */
        @Override
        public void unlock() {
        }

        /** FUNCTION RANDOM seeded with the task number; the PIC 9(8) result keeps its last eight digits. */
        @Override
        public String drawFrom(CustomerNumberRange range) {
            BigDecimal low = range.low();
            BigDecimal drawn = Funcs.integer(new Funcs.Random().next(BigDecimal.valueOf(task.taskNumber()))
                    .multiply(range.high().subtract(low))
                    .add(low));
            Cobol.move(BigDecimal.valueOf(Cobol.binary(drawn, 8, false, false, CS)), number, CS);
            return Cobol.moveText(number, 10, CS);
        }

        /** READ FILE('KSDSCUST') INTO(CA-AREA) LENGTH(225) RIDFLD(number) KEYLENGTH(10) GTEQ. */
        @Override
        public String firstAtOrAbove(String drawn) {
            Storage customer = blank(225);
            byte[] key = DetCics.bytes(number);
            CicsTask.FileRead<byte[]> read = task.readSearchEvent(FILE, key, false, 225, false,
                    () -> store().search(key, 10, true));
            if (read.record() == null) {
                if (read.resp() != 0) {
                    return drawn;
                }
            } else if (DetCics.readInto(Field.group(customer, 0, 225), read.record(), 225, false) != 0) {
                return drawn;
            }
            Cobol.move(Field.alphanumeric(customer, 0, 10, false), number, CS);
            return Cobol.moveText(number, 10, CS);
        }

        private DetCics.Store<CaCustomerNum> store() {
            if (CicsTask.undefinableFile(FILE) || task.undefinedInRegion(FILE)) {
                return DetCics.Store.undefined(CS);
            }
            return new DetCics.Store<CaCustomerNum>(records::findAll, e -> e.toRecord(CS),
                    b -> CaCustomerNum.fromRecord(b, CS), e -> task.write(FILE, () -> records.save(e)),
                    e -> task.write(FILE, () -> records.delete(e)), 0, 10, CS)
                    .withFindById(record -> records.findById(id(record)))
                    .withLengths(CicsTask.recordLengths("CaCustomerNum"));
        }

        /** SEND TEXT LENGTH(24) WAIT ERASE FREEKB. */
        @Override
        public void send(HighCustomerAnswer answer) {
            int[] planned = task.planned("SEND-TEXT", "-");
            if (planned[0] == 0) {
                task.sendText(answer.text(), 24, "ERASE", "FREEKB", "WAIT");
            }
            check(planned[0]);
        }

        /** Spaces to COMMA-DATA, then the label and the number. */
        @Override
        public void reply(HighCustomerAnswer answer) {
            Arrays.fill(area.bytes, 0, 84, " ".getBytes(CS)[0]);
            Cobol.move(HighCustomerAnswer.LABEL, Field.alphanumeric(area, 0, 14, false), CS);
            Cobol.move(number, Field.zoned(area, 14, 10, 0, false, false, false), CS);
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

    /** The COMMAREA before the caller's is copied in: spaces, with zeros in its one numeric item. */
    private static Storage blankCommarea() {
        Storage area = blank(COMMAREA_LENGTH);
        Arrays.fill(area.bytes, 14, 24, "0".getBytes(CS)[0]);
        Arrays.fill(area.bytes, 84, COMMAREA_LENGTH, (byte) 0);
        return area;
    }

    private static Long id(byte[] record) {
        return Cobol.num(Field.zoned(Storage.of(record), 0, 10, 0, false, false, false), CS).longValue();
    }

    private static void write(Lgicvs01Dfhcommarea dto, Storage area) {
        if (dto == null) {
            return;
        }
        Cobol.move(dto.getCommaDataH() == null ? "" : dto.getCommaDataH(),
                Field.alphanumeric(area, 0, 14, false), CS);
        Cobol.move(dto.getCommaDataHigh() == null ? BigDecimal.ZERO
                : new BigDecimal(dto.getCommaDataHigh().toString()),
                Field.zoned(area, 14, 10, 0, false, false, false), CS);
    }

    private static void read(Lgicvs01Dfhcommarea dto, Storage area) {
        dto.setCommaDataH(Cobol.text(Field.alphanumeric(area, 0, 14, false), CS));
        dto.setCommaDataHigh(Cobol.num(Field.zoned(area, 14, 10, 0, false, false, false), CS).longValue());
    }

    /** The task ended (an abend): unwinds the program. */
    private static final class TaskEnded extends RuntimeException {
        private static final long serialVersionUID = 1L;
    }

    public Lgicvs01Dfhcommarea handleTransaction(String transid, Lgicvs01Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.transaction(transid, request);
        region.run(task, PROGRAM, this::runTask);
        return task.returned(Lgicvs01Dfhcommarea.class);
    }

    public Lgicvs01Dfhcommarea handleTransaction(String transid, Lgicvs01Dfhcommarea request, byte[] area) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.transaction(transid, request, area);
        region.run(task, PROGRAM, this::runTask);
        lastAnswerBytes = task.returnedBytes();
        return task.returned(Lgicvs01Dfhcommarea.class);
    }

    /** The bytes the last byte-carrying handleTransaction's RETURN passed on (a copy; null: none). */
    public byte[] lastAnswerBytes() {
        return DetCics.copyBytes(lastAnswerBytes);
    }
}
