package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.cobolrt.sql.DetSql;
import com.gitgalaxy.modernized.customer.CustomerDetails;
import com.gitgalaxy.modernized.dto.contract.Lgicdb01Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.LgstsqDfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.errorlog.CaErrorMsg;
import com.gitgalaxy.modernized.errorlog.LgicErrorMsg;
import com.gitgalaxy.modernized.repository.db2.CustomerRepository;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;
import java.util.function.BiFunction;
import org.springframework.stereotype.Service;

/**
 * GenApp's inquire-customer database service (CICS program LGICDB01), LINKed with the LGCMAREA COMMAREA. The rules are
 * CustomerInquiry's; this class is its CICS entry and its adapters: the Db2 CUSTOMER table and the incident report.
 */
@Service
public class Lgicdb01Service {

    static final String PROGRAM = "LGICDB01";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final int COMMAREA_LENGTH = 32500;
    private static final long ABSTIME_DIGITS = 100_000_000L;  // WS-ABSTIME PIC S9(8) COMP keeps eight digits
    /** The SELECT's place in the program (a planned SQL fault is planned there). */
    static final String SELECT_STATEMENT = "LGICDB01:169";

    private final CustomerRepository customers;
    private byte[] lastLinkBytes;

    public Lgicdb01Service(CustomerRepository customers) {
        this.customers = customers;
    }

    /** Inquire on a customer: the request's customer number, answered with the row of the CUSTOMER table. */
    static final class CustomerInquiry {

        /** What CA-RETURN-CODE tells the caller. */
        enum Answer {
            FOUND("00"), TOO_SHORT("98"), NOT_FOUND("01"), FAILED("90");

            final String code;

            Answer(String code) {
                this.code = code;
            }

            /** Of the SELECT's SQLCODE: no such row (+100) and a deadlock or timeout (-913) read the same. */
            static Answer of(int sqlcode) {
                return switch (sqlcode) {
                    case 0 -> FOUND;
                    case 100, -913 -> NOT_FOUND;
                    default -> FAILED;
                };
            }
        }

        /** The SELECT's SQLCODE and what its host variables hold after it. */
        record Selection(int sqlcode, CustomerDetails details) {
        }

        interface Request {
            void answer(Answer answer);

            void show(CustomerDetails details);
        }

        interface CustomerTable {
            /** Read the row of the request's customer. */
            Selection select();
        }

        interface Incidents {
            void selectFailed(int sqlcode);

            void noCommarea();

            RuntimeException abend(String code);
        }

        interface Ports extends CustomerTable, Incidents {
        }

        static void run(int calen, Request request, Ports ports) {
            if (calen == 0) {
                ports.noCommarea();
                throw ports.abend("LGCA");
            }
            request.answer(Answer.FOUND);  // until the SELECT says otherwise
            if (calen < 90) {
                request.answer(Answer.TOO_SHORT);
                return;
            }
            Selection selection = ports.select();
            request.show(selection.details());  // unchanged where the SELECT assigned nothing
            Answer answer = Answer.of(selection.sqlcode());
            request.answer(answer);
            if (answer == Answer.FAILED) {
                ports.selectFailed(selection.sqlcode());
            }
        }
    }

    /** One task of the program: the request its COMMAREA holds, answered in the COMMAREA. */
    public void runTask(CicsTask task) {
        boolean truncBinary = Cobol.swapTruncBinary(true);  // TRUNC(STD), NUMPROC(NOPFD)
        boolean numprocPfd = Cobol.swapNumprocPfd(false);
        try {
            Request request = new Request(task);
            try {
                request.binding.run(() -> CustomerInquiry.run(request.binding.calen(), request, request));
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

    /** A fresh SQLCA (as its INCLUDE leaves it). */
    private static Storage sqlca() {
        Storage s = new Storage(136);
        byte[] blank = " ".getBytes(CS);
        for (int[] run : new int[][] {{0, 8}, {18, 96}, {120, 136}}) {
            Arrays.fill(s.bytes, run[0], run[1], blank[0]);
        }
        return s;
    }

    /** The nine items the SELECT reads into, where the COMMAREA holds them. */
    private static Field[] customerItems(Storage area) {
        int[][] at = {{18, 10}, {28, 20}, {48, 10}, {58, 20}, {78, 4}, {82, 8}, {93, 20}, {113, 20}, {133, 100}};
        Field[] items = new Field[at.length];
        for (int i = 0; i < at.length; i++) {
            items[i] = Field.alphanumeric(area, at[i][0], at[i][1], false);
        }
        return items;
    }

    /** An item's text, its trailing blanks dropped (a MOVE back pads them again). */
    private static String entered(Field item) {
        return Cobol.text(item, CS).replaceAll(" +$", "");
    }

    private final class Request implements CustomerInquiry.Request, CustomerInquiry.Ports {

        private final CicsTask task;
        private final Storage area = blankCommarea();
        private final Field returnCode = Field.zoned(area, 6, 2, 0, false, false, false);
        private final Field customerNumber = Field.zoned(area, 8, 10, 0, false, false, false);
        private final CommareaBinding binding;

        Request(CicsTask task) {
            this.task = task;
            binding = CommareaBinding.of(task, area, CS)
                    .typed(Lgicdb01Dfhcommarea.class, COMMAREA_LENGTH,
                            Lgicdb01Service::write, Lgicdb01Service::read)
                    .bind();
        }

        @Override
        public void answer(CustomerInquiry.Answer answer) {
            Cobol.move(answer.code, returnCode, CS);
        }

        @Override
        public CustomerInquiry.Selection select() {
            Storage sqlca = sqlca();
            Field ca = Field.group(sqlca, 0, 136);
            // DB2-CUSTOMERNUMBER-INT is S9(9) COMP: a ten-digit number's last nine digits
            Field key = Field.binary(new Storage(4), 0, 9, 0, true, false);
            Cobol.move(customerNumber, key, CS);
            Storage host = new Storage(COMMAREA_LENGTH);
            System.arraycopy(area.bytes, 0, host.bytes, 0, COMMAREA_LENGTH);
            Field[] items = customerItems(host);
            Map<String, Object> p = new HashMap<>();
            p.put("db2CustomernumberInt", DetSql.numIn(key, CS));
            Map<String, Object> row = DetSql.selectOne(ca, SELECT_STATEMENT, () -> customers.selectL169Lgicdb01(p), CS);
            if (row != null) {
                // a NULL column is SQLCODE -305: the items before it are assigned, the rest are not
                DetSql.into(ca, row, "XXXXXXXXX", items, new Field[items.length], null, CS);
            }
            int sqlcode = Cobol.num(Field.binary(sqlca, 12, 9, 0, true, true), CS).intValue();
            return new CustomerInquiry.Selection(sqlcode, new CustomerDetails(entered(items[0]), entered(items[1]),
                    entered(items[2]), entered(items[3]), entered(items[4]), entered(items[5]), entered(items[6]),
                    entered(items[7]), entered(items[8])));
        }

        @Override
        public void show(CustomerDetails d) {
            String[] values = {d.firstName(), d.lastName(), d.dateOfBirth(), d.houseName(), d.houseNumber(),
                    d.postcode(), d.mobilePhone(), d.homePhone(), d.emailAddress()};
            Field[] items = customerItems(area);
            for (int i = 0; i < items.length; i++) {
                Cobol.move(values[i], items[i], CS);
            }
        }

        @Override
        public void selectFailed(int sqlcode) {
            report((date, time) -> LgicErrorMsg.inquiry(date, time,
                    LgicErrorMsg.statement(Cobol.text(customerNumber, CS)), sqlcode));
        }

        @Override
        public void noCommarea() {
            report((date, time) -> LgicErrorMsg.inquiry(date, time, " NO COMMAREA RECEIVED", 0));  // the SQLCODE is still zero
        }

        private void report(BiFunction<String, String, LgicErrorMsg> record) {
            long now = task.asktime() % ABSTIME_DIGITS;  // the 1900 date the source formats is kept
            LgicErrorMsg message = record.apply(CicsTask.formatDate(now, "MMDDYYYY", ""),
                    CicsTask.formatTime(now, ""));
            log(message.line().getBytes(CS));
            if (binding.calen() > 0) {
                log(CaErrorMsg.of(area.bytes, binding.calen()).toBytes(CS));
            }
        }

        @Override
        public RuntimeException abend(String code) {
            if (task.abend(code) != null) {
                throw new IllegalStateException("a HANDLE exit in a program without HANDLE");
            }
            return ended();
        }

        /** LINK LGSTSQ with the message. */
        private void log(byte[] message) {
            Storage linked = Cobol.commarea(Field.group(Storage.of(message), 0, message.length),
                    Math.max(90, message.length));
            LgstsqDfhcommarea dto = new LgstsqDfhcommarea();
            dto.setCommaData(Cobol.text(Field.alphanumeric(linked, 0, 90, false), CS));
            String resp = task.link("LGSTSQ", dto, message.length, linked.bytes);
            checkLink(resp);
        }

        /** A LINK that ended the task, or answered other than NORMAL, ends the program. */
        private void checkLink(String resp) {
            if (task.ended()) {
                throw ended();
            }
            if (DetCics.resp(resp) != 0) {
                DetCics.resolveCondition(Map.of(), task, DetCics.condition(DetCics.resp(resp)), Map.of(), this::ended);
            }
        }

        private TaskEnded ended() {
            return DetCics.abended(task, binding::toCaller, TaskEnded::new);
        }
    }

    private static Storage blankCommarea() {
        Storage area = new Storage(COMMAREA_LENGTH);
        Arrays.fill(area.bytes, " ".getBytes(CS)[0]);
        Arrays.fill(area.bytes, 6, 18, "0".getBytes(CS)[0]);
        return area;
    }

    private static void write(Lgicdb01Dfhcommarea dto, Storage area) {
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

    private static void read(Lgicdb01Dfhcommarea dto, Storage area) {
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

    public Lgicdb01Dfhcommarea handleLink(Lgicdb01Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request);
        region.run(task, PROGRAM, this::runTask);
        return request;
    }

    public Lgicdb01Dfhcommarea handleLink(Lgicdb01Dfhcommarea request, byte[] area) {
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
