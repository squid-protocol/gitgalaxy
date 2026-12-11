package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.batch.Sysout;
import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Figurative;
import com.gitgalaxy.modernized.cobolrt.Funcs;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.customer.Customer;
import com.gitgalaxy.modernized.customer.Customer.CustomerDate;
import com.gitgalaxy.modernized.customer.CustomerFile;
import com.gitgalaxy.modernized.customer.CustomerInquiry;
import com.gitgalaxy.modernized.customer.CustomerKey;
import com.gitgalaxy.modernized.customer.InquiryStatus;
import com.gitgalaxy.modernized.dto.contract.AbndprocDfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.OutputData;
import com.gitgalaxy.modernized.entity.vsam.OutputDataKey;
import com.gitgalaxy.modernized.repository.vsam.OutputDataRepository;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.Map;
import java.util.Set;

/**
 * INQCUST's CICS side for one task: the CUSTOMER file's commands, the pause between retries, the abend exit
 * (HANDLE ABEND), the incident report through ABNDPROC, and FUNCTION RANDOM's sequence. The inquiry's rules
 * (customer.CustomerInquiry) see only the ports it implements.
 */
final class InqcustCics implements CustomerFile, CustomerInquiry.RandomNumbers, CustomerInquiry.Incidents {

    static final String FILE = "CUSTOMER";
    static final String ABEND_EXIT = "ABEND-HANDLING";
    static final String ABEND_PROGRAM = "ABNDPROC";
    static final String PROGRAM = "INQCUST ";
    private static final Set<String> STORM_DRAIN_ABENDS = Set.of("AFCR", "AFCS", "AFCT");
    private static final int NORMAL = 0;
    private static final int NOTFND = 13;
    private static final int SYSIDERR = 53;

    /** Control left the inquiry for the program's abend exit. */
    static final class AbendExit extends RuntimeException {
        AbendExit() {
            super(null, null, false, false);
        }
    }

    /** The task ended abnormally: nothing of the program runs after it. */
    static final class TaskEnded extends RuntimeException {
        TaskEnded() {
            super(null, null, false, false);
        }
    }

    private final CicsTask task;
    private final Charset cs;
    private final OutputDataRepository table;
    private DetCics.Store<OutputData> store;
    private final Field taskNumber;  // EIBTASKN (packed S9(7))
    private final Funcs.Random randoms = new Funcs.Random();
    private final Cobol.Dc one = new Cobol.Dc("1");
    private byte[] browseKey;

    InqcustCics(CicsTask task, Charset cs, OutputDataRepository table) {
        this.task = task;
        this.cs = cs;
        this.table = table;
        taskNumber = Field.packed(new Storage(4), 0, 7, 0, true);
        Cobol.store(taskNumber, BigDecimal.valueOf(task.taskNumber()), false, cs);
    }

    // ---- the CUSTOMER file -----------------------------------------------------------------------------------------

    @Override
    public Read read(CustomerKey key) {
        byte[] rid = key.digits().getBytes(cs);
        CicsTask.FileRead<byte[]> r = task.read(FILE, () -> customers().find(rid));
        afterCommand();
        Customer found = r.resp() == NORMAL && r.record() != null ? customer(r.record()) : null;
        return new Read(status(r.resp()), r.resp(), r.resp2(), found);
    }

    @Override
    public Status startBrowseAtEnd() {
        browseKey = new byte[16];
        Arrays.fill(browseKey, (byte) 0xFF);  // HIGH-VALUES: past every key
        int resp = task.startbr(FILE, new String(browseKey, cs), false, () -> customers().keys());
        afterCommand();
        return status(resp);
    }

    @Override
    public Previous readPrevious() {
        CicsTask.Browsed b = task.readprev(FILE, new String(browseKey, cs));
        if (b.normal()) {
            browseKey = b.key().getBytes(cs);
        }
        afterCommand();
        long number = b.normal() ? Cobol.num(Field.zoned(Storage.of(browseKey), 6, 10, 0, false, false, false), cs).longValue() : 0;
        return new Previous(status(b.resp()), number);
    }

    @Override
    public Status endBrowse() {
        int resp = task.endbr(FILE);
        afterCommand();
        return status(resp);
    }

    @Override
    public void pauseBeforeRetry() {
        int[] planned = task.planned("DELAY", "-");
        if (planned[0] == 0) {
            planned = task.delayOrInvreq(CicsTask.delayMillis(null, null, null, Long.valueOf(3), null),
                    CicsTask.delayRange(null, null, null, Long.valueOf(3), null), "DELAY out of range");
        }
        if (planned[0] != 0) {
            condition(planned[0]);
        }
    }

    private DetCics.Store<OutputData> customers() {
        if (CicsTask.undefinableFile(FILE) || task.undefinedInRegion(FILE)) {
            return DetCics.Store.undefined(cs);
        }
        if (store == null) {
            store = new DetCics.Store<OutputData>(table::findAll, e -> e.toRecord(cs), b -> OutputData.fromRecord(b, cs),
                    e -> task.write(FILE, () -> table.save(e)), e -> task.write(FILE, () -> table.delete(e)), 4, 16, cs)
                    .withFindById(rec -> table.findById(idOf(rec))).withLengths(CicsTask.recordLengths("OutputData"));
        }
        return store;
    }

    private OutputDataKey idOf(byte[] rec) {
        Storage s = Storage.of(rec);
        OutputDataKey k = new OutputDataKey();
        k.setCustomerSortcode(Cobol.num(Field.zoned(s, 4, 6, 0, false, false, false), cs).intValue());
        k.setCustomerNumber(Cobol.num(Field.zoned(s, 10, 10, 0, false, false, false), cs).longValue());
        return k;
    }

    /** A CUSTOMER record (259 bytes; a shorter one keeps the cleared record's values past its end). */
    private Customer customer(byte[] record) {
        Storage s = new Storage(259);
        Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(s, 0, 4, false), cs);
        Cobol.moveFigurative(Figurative.ZEROS, Field.zoned(s, 4, 16, 0, false, false, false), cs);
        Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(s, 20, 220, false), cs);
        Cobol.moveFigurative(Figurative.ZEROS, Field.zoned(s, 240, 19, 0, false, false, false), cs);
        DetCics.put(Field.alphanumeric(s, 0, 259, false), record);
        return new Customer(
                text(s, 0, 4),
                new CustomerKey(number(s, 4, 6).intValue(), number(s, 10, 10).longValue()),
                text(s, 20, 60).stripTrailing(),
                text(s, 80, 160).stripTrailing(),
                CustomerDate.ofDigits(text(s, 240, 8)),
                number(s, 248, 3).intValue(),
                CustomerDate.ofDigits(text(s, 251, 8)));
    }

    // ---- FUNCTION RANDOM: the oracle's generator, seeded by the task number --------------------------------------

    @Override
    public long first(long lastNumber) {
        return draw(lastNumber, randoms.next(Cobol.num(taskNumber, cs)));
    }

    @Override
    public long next(long lastNumber) {
        return draw(lastNumber, randoms.next());
    }

    /** ((last - 1) * random) + 1, kept to ten digits, computed as the program's COMPUTE does. */
    private long draw(long lastNumber, BigDecimal random) {
        BigDecimal v = Cobol.add(Cobol.align(Cobol.subtract(BigDecimal.valueOf(lastNumber), one), 0).multiply(random), one);
        return Cobol.zoned(v, 10, 0, false, false, cs).longValue();
    }

    // ---- incidents and the abend exit ------------------------------------------------------------------------------

    @Override
    public RuntimeException readFailed(CustomerKey key, Read read, boolean onRetry) {
        AbendInfo info = new AbendInfo(task, cs, taskNumber, read.resp(), read.resp2(), "CVR1", PROGRAM,
                (resp, resp2) -> "RCV010 - CUSTOMER VSAM RECORD KEY=" + key.digits() + " GAVE VSAM RC=" + " EIBRESP=" + resp
                        + " RESP2=" + resp2);  // fmt: skip
        report(info);
        Sysout.display("CUSTOMER VSAM RECORD KEY=", key.digits(), " GAVE VSAM RC=", binaryText(read.resp()));
        if (onRetry) {
            Sysout.display("ON A RETRY");
        }
        return abendCancel("CVR1");
    }

    /**
     * The abend exit: a VSAM RLS abend (AFCR / AFCS / AFCT) is left to CICS workload management's "storm drain" --
     * the work is rolled back and the caller told so (failure 2); any other abend is taken.
     */
    void abendExit(InquiryStatus status) {
        String abcode = String.format("%-4.4s", task.abcode() == null ? "" : task.abcode());
        if (!STORM_DRAIN_ABENDS.contains(abcode)) {
            String exit = task.abend(abcode.strip());
            throw exit == null ? new TaskEnded() : new AbendExit();
        }
        Sysout.display("INQCUST: Check-For-Storm-Drain-VSAM: Storm ", "Drain condition (Abend ", abcode, ") ", "has been met.");
        int[] rollback = task.planned("ROLLBACK", "-");
        if (rollback[0] == 0) {
            task.rollback();
        }
        if (rollback[0] != NORMAL) {
            AbendInfo info = new AbendInfo(task, cs, taskNumber, rollback[0], rollback[1], "HROL", PROGRAM,
                    (resp, resp2) -> "AH010 -Unable to perform SYNCPOINT ROLLBACK." + " Possible integrity issue following VSAM RLS "
                            + " abend." + " EIBRESP=" + resp + " RESP2=" + resp2);  // fmt: skip
            report(info);
            Sysout.display("INQCUST: Unable to perform Synpoint Rollback.", " Possible Integrity issue following VSAM RLS abend",
                    " RESP CODE=", binaryText(rollback[0]), " RESP2 CODE=", binaryText(rollback[1]));  // fmt: skip
            throw abendCancel("HROL");
        }
        status.failed(InquiryStatus.Failure.STORM_DRAIN);
    }

    /** LINK ABNDPROC with the incident: it logs it. */
    private void report(AbendInfo info) {
        Storage area = Cobol.commarea(info.whole(), AbendInfo.LENGTH);
        AbndprocDfhcommarea dto = info.toDto(Cobol.commarea(info.whole(), AbendInfo.LENGTH));
        String resp = task.link(ABEND_PROGRAM, dto, AbendInfo.LENGTH, area.bytes);
        afterCommand();
        if (DetCics.resp(resp) != NORMAL) {
            condition(DetCics.resp(resp));
        }
    }

    private RuntimeException abendCancel(String abcode) {
        String exit = task.abendCancel(abcode);
        return exit == null ? new TaskEnded() : new AbendExit();
    }

    /** After a command: an abend it raised goes to the abend exit, or has ended the task. */
    private void afterCommand() {
        if (task.abendExit() != null) {
            throw new AbendExit();
        }
        if (task.ended()) {
            throw new TaskEnded();
        }
    }

    /** A condition no RESP option caught: CICS's default action -- ignored, or an abend (to the exit, if set). */
    private void condition(int resp) {
        int to = DetCics.resolveCondition(Map.of(), task, DetCics.condition(resp), Map.of(ABEND_EXIT, 0), TaskEnded::new);
        if (to >= 0) {
            throw new AbendExit();
        }
    }

    private static Status status(int resp) {
        return switch (resp) {
            case NORMAL -> Status.NORMAL;
            case NOTFND -> Status.NOT_FOUND;
            case SYSIDERR -> Status.SYSTEM_UNAVAILABLE;
            default -> Status.OTHER;
        };
    }

    /** A response code as DISPLAY shows the program's binary S9(8) field. */
    private String binaryText(int value) {
        Field f = Field.binary(new Storage(4), 0, 8, 0, true, false);
        Cobol.store(f, BigDecimal.valueOf(value), false, cs);
        return Cobol.displayText(f, cs);
    }

    private String text(Storage s, int at, int length) {
        return Cobol.text(Field.alphanumeric(s, at, length, false), cs);
    }

    private BigDecimal number(Storage s, int at, int digits) {
        return Cobol.num(Field.zoned(s, at, digits, 0, false, false, false), cs);
    }
}
