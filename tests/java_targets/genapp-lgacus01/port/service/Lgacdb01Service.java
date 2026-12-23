package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.cobolrt.sql.DetSql;
import com.gitgalaxy.modernized.dto.contract.Lgacdb01Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgacdb02Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgacvs01Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.LgstsqDfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.errorlog.CaErrorMsg;
import com.gitgalaxy.modernized.errorlog.LgacErrorMsg;
import com.gitgalaxy.modernized.repository.db2.CustomerRepository;
import com.gitgalaxy.modernized.repository.db2.Db2ValuesRepository;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;
import java.util.OptionalLong;
import java.util.function.BiFunction;
import org.springframework.stereotype.Service;

/**
 * GenApp's add-customer database service (CICS program LGACDB01), LINKed with the LGCMAREA COMMAREA. The rules are
 * CustomerRegistration's; this class is its CICS entry and its adapters: the customer number counter, the Db2
 * CUSTOMER table, the LINKs to the customer file (LGACVS01) and to the security table (LGACDB02), and the
 * incident report.
 */
@Service
public class Lgacdb01Service {

    static final String PROGRAM = "LGACDB01";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final int COMMAREA_LENGTH = 32500;
    private static final long ABSTIME_DIGITS = 100_000_000L;  // WS-ABSTIME PIC S9(8) COMP keeps eight digits
    private static final long COUNTER_DIGITS = 100_000_000L;  // LastCustNum PIC S9(8) COMP keeps eight digits
    private static final String COUNTER_POOL = "GENA";
    private static final String COUNTER = "GENACUSTNUM";
    private static final int FILE_COMMAREA_LENGTH = 225;  // what the LINK to LGACVS01 passes
    /** The statements' places in the program (a planned SQL fault is planned there). */
    static final String INSERT_NUMBERED = "LGACDB01:222";
    static final String INSERT_IDENTITY = "LGACDB01:251";
    static final String READ_IDENTITY = "LGACDB01:280";

    private final CustomerRepository customers;
    private final Db2ValuesRepository values;
    private byte[] lastLinkBytes;

    public Lgacdb01Service(CustomerRepository customers, Db2ValuesRepository values) {
        this.customers = customers;
        this.values = values;
    }

    /**
     * Register a new customer: a number from the named counter (or, without a counter, from the table's identity),
     * the CUSTOMER row, the customer file record and the first password.
     */
    static final class CustomerRegistration {

        /** What CA-RETURN-CODE tells the caller. */
        enum Answer {
            ADDED("00"), TOO_SHORT("98"), FAILED("90");

            final String code;

            Answer(String code) {
                this.code = code;
            }
        }

        /** The request's nine customer items (the fields of the shared record of the other customer programs). */
        record CustomerDetails(String firstName, String lastName, String dateOfBirth, String houseName,
                String houseNumber, String postcode, String mobilePhone, String homePhone, String emailAddress) {
        }

        /** A new customer's security row: the default password's checksum, no changes yet, state N. */
        record Password(String checksum, String changes, String state) {

            static final Password INITIAL = new Password("5732fec825535eeafb8fac50fee3a8aa", "0000", "N");
        }

        interface Request {
            void answer(Answer answer);

            CustomerDetails details();

            void assigned(long customerNumber);
        }

        interface CustomerNumbers {
            /** The counter's next number; empty where the counter cannot be used. */
            OptionalLong next();
        }

        interface CustomerTable {
            /** INSERT the row under this number; the SQLCODE. */
            int insert(long customerNumber, CustomerDetails details);

            /** INSERT the row under the table's own number; the SQLCODE. */
            int insert(CustomerDetails details);

            /** The number the table gave the last row. */
            long assignedNumber();
        }

        interface FollowOn {
            void writeCustomerFile();

            void addPassword(long customerNumber, Password password);
        }

        interface Incidents {
            void insertFailed(int sqlcode);

            void noCommarea();

            RuntimeException abend(String code);
        }

        interface Ports extends CustomerNumbers, CustomerTable, FollowOn, Incidents {
        }

        static void run(int calen, Request request, Ports ports) {
            if (calen == 0) {
                ports.noCommarea();
                throw ports.abend("LGCA");
            }
            request.answer(Answer.ADDED);  // until the INSERT says otherwise
            if (calen < 90) {
                request.answer(Answer.TOO_SHORT);
                return;
            }
            OptionalLong counted = ports.next();
            CustomerDetails details = request.details();
            int sqlcode = counted.isPresent() ? ports.insert(counted.getAsLong(), details) : ports.insert(details);
            if (sqlcode != 0) {
                request.answer(Answer.FAILED);
                ports.insertFailed(sqlcode);
                return;
            }
            long number = counted.isPresent() ? counted.getAsLong() : ports.assignedNumber();
            request.assigned(number);
            ports.writeCustomerFile();
            ports.addPassword(number, Password.INITIAL);
        }
    }

    /** One task of the program: the request its COMMAREA holds, answered in the COMMAREA. */
    public void runTask(CicsTask task) {
        boolean truncBinary = Cobol.swapTruncBinary(true);  // TRUNC(STD), NUMPROC(NOPFD)
        boolean numprocPfd = Cobol.swapNumprocPfd(false);
        try {
            Request request = new Request(task);
            try {
                request.binding.run(() -> CustomerRegistration.run(request.binding.calen(), request, request));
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

    /** The nine customer items, where the COMMAREA holds them. */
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

    /** A PIC S9(9) COMP host variable. */
    private static Field integer() {
        return Field.binary(new Storage(4), 0, 9, 0, true, false);
    }

    private static int sqlcode(Storage sqlca) {
        return Cobol.num(Field.binary(sqlca, 12, 9, 0, true, true), CS).intValue();
    }

    /** The INSERT's host variables for the nine customer items. */
    private static Map<String, Object> insertParameters(CustomerRegistration.CustomerDetails d) {
        String[] names = {"caFirstName", "caLastName", "caDob", "caHouseName", "caHouseNum", "caPostcode",
                "caPhoneMobile", "caPhoneHome", "caEmailAddress"};
        String[] entered = {d.firstName(), d.lastName(), d.dateOfBirth(), d.houseName(), d.houseNumber(),
                d.postcode(), d.mobilePhone(), d.homePhone(), d.emailAddress()};
        Field[] items = customerItems(new Storage(COMMAREA_LENGTH));
        Map<String, Object> p = new HashMap<>();
        for (int i = 0; i < names.length; i++) {
            Cobol.move(entered[i], items[i], CS);
            p.put(names[i], DetSql.charIn(items[i], CS));
        }
        return p;
    }

    private final class Request implements CustomerRegistration.Request, CustomerRegistration.Ports {

        private final CicsTask task;
        private final Storage area = blankCommarea();
        private final Field returnCode = Field.zoned(area, 6, 2, 0, false, false, false);
        private final Field customerNumber = Field.zoned(area, 8, 10, 0, false, false, false);
        private final CommareaBinding binding;

        Request(CicsTask task) {
            this.task = task;
            binding = CommareaBinding.of(task, area, CS)
                    .typed(Lgacdb01Dfhcommarea.class, COMMAREA_LENGTH,
                            Lgacdb01Service::write, Lgacdb01Service::read)
                    .bind();
        }

        @Override
        public void answer(CustomerRegistration.Answer answer) {
            Cobol.move(answer.code, returnCode, CS);
        }

        @Override
        public CustomerRegistration.CustomerDetails details() {
            Field[] items = customerItems(area);
            return new CustomerRegistration.CustomerDetails(entered(items[0]), entered(items[1]), entered(items[2]),
                    entered(items[3]), entered(items[4]), entered(items[5]), entered(items[6]), entered(items[7]),
                    entered(items[8]));
        }

        @Override
        public OptionalLong next() {
            long[] counter = task.getCounter(COUNTER_POOL, COUNTER);
            counter = task.fullwordGet(COUNTER_POOL, COUNTER, counter);  // [RESP, RESP2, value]
            return counter[0] == 0 ? OptionalLong.of(counter[2] % COUNTER_DIGITS) : OptionalLong.empty();
        }

        @Override
        public int insert(long number, CustomerRegistration.CustomerDetails details) {
            Field key = integer();
            Cobol.move(BigDecimal.valueOf(number), key, CS);
            Map<String, Object> p = insertParameters(details);
            p.put("db2CustomernumInt", DetSql.numIn(key, CS));
            Storage sqlca = sqlca();
            DetSql.update(Field.group(sqlca, 0, 136), INSERT_NUMBERED,
                    () -> customers.insertL222Lgacdb01(p), false, CS);
            return sqlcode(sqlca);
        }

        @Override
        public int insert(CustomerRegistration.CustomerDetails details) {
            Map<String, Object> p = insertParameters(details);
            Storage sqlca = sqlca();
            DetSql.update(Field.group(sqlca, 0, 136), INSERT_IDENTITY,
                    () -> customers.insertL251Lgacdb01(p), false, CS);
            return sqlcode(sqlca);
        }

        @Override
        public long assignedNumber() {
            Field number = integer();  // zero where the statement assigns nothing
            Field ca = Field.group(sqlca(), 0, 136);
            Map<String, Object> row = DetSql.selectOne(ca, READ_IDENTITY,
                    () -> values.setL280Lgacdb01(new HashMap<>()), CS);
            if (row != null) {
                DetSql.into(ca, row, "N", new Field[] {number}, new Field[] {null}, null, CS);
            }
            return Cobol.num(number, CS).longValue();
        }

        @Override
        public void assigned(long number) {
            Cobol.move(BigDecimal.valueOf(number), customerNumber, CS);
        }

        @Override
        public void writeCustomerFile() {
            Field commarea = Field.group(area, 0, COMMAREA_LENGTH);
            Storage linked = Cobol.commarea(commarea, COMMAREA_LENGTH);
            Lgacvs01Dfhcommarea dto = new Lgacvs01Dfhcommarea();
            dto.setCaRequestId(Cobol.text(Field.alphanumeric(linked, 0, 6, false), CS));
            dto.setCaReturnCode(Cobol.num(Field.zoned(linked, 6, 2, 0, false, false, false), CS).intValue());
            dto.setCaCustomerNum(Cobol.num(Field.zoned(linked, 8, 10, 0, false, false, false), CS).longValue());
            dto.setCaRequestSpecific(
                    Cobol.text(Field.alphanumeric(linked, 18, COMMAREA_LENGTH - 18, false), CS));
            String resp = task.link("LGACVS01", dto, FILE_COMMAREA_LENGTH, linked.bytes);
            if ("NORMAL".equals(resp)) {
                if (!task.linkAreaBack()) {
                    copy(dto, linked);
                }
                Cobol.commareaBack(linked, commarea);
            }
            checkLink(resp);
        }

        /** LINK LGACDB02 with its own COMMAREA (CDB2AREA), of which it reads nothing back. */
        @Override
        public void addPassword(long number, CustomerRegistration.Password password) {
            Storage linked = new Storage(COMMAREA_LENGTH);
            Arrays.fill(linked.bytes, " ".getBytes(CS)[0]);
            Cobol.move("02ACUS", Field.alphanumeric(linked, 0, 6, false), CS);
            Cobol.move(BigDecimal.ZERO, Field.zoned(linked, 6, 2, 0, false, false, false), CS);
            Cobol.move(BigDecimal.valueOf(number), Field.zoned(linked, 8, 10, 0, false, false, false), CS);
            Cobol.move(password.checksum(), Field.alphanumeric(linked, 18, 32, false), CS);
            Cobol.move(password.changes(), Field.alphanumeric(linked, 50, 4, false), CS);
            Cobol.move(password.state(), Field.alphanumeric(linked, 54, 1, false), CS);
            Lgacdb02Dfhcommarea dto = new Lgacdb02Dfhcommarea();
            dto.setD2RequestId("02ACUS");
            dto.setD2ReturnCode(0);
            dto.setD2CustomerNum(number);
            dto.setD2CustsecrPass(password.checksum());
            dto.setD2CustsecrCount(password.changes());
            dto.setD2CustsecrState(password.state());
            dto.setD2CustsecrData(Cobol.text(Field.alphanumeric(linked, 55, COMMAREA_LENGTH - 55, false), CS));
            checkLink(task.link("LGACDB02", dto, COMMAREA_LENGTH, linked.bytes));
        }

        @Override
        public void insertFailed(int sqlcode) {
            report((date, time) -> LgacErrorMsg.database(date, time, PROGRAM,
                    LgacErrorMsg.statement(" INSERT CUSTOMER"), sqlcode));
        }

        @Override
        public void noCommarea() {
            report((date, time) -> LgacErrorMsg.database(date, time, PROGRAM, " NO COMMAREA RECEIVED", 0));  // the SQLCODE is still zero
        }

        private void report(BiFunction<String, String, LgacErrorMsg> record) {
            long now = task.asktime() % ABSTIME_DIGITS;  // the 1900 date the source formats is kept
            LgacErrorMsg message = record.apply(CicsTask.formatDate(now, "MMDDYYYY", ""),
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

    private static void write(Lgacdb01Dfhcommarea dto, Storage area) {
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

    private static void read(Lgacdb01Dfhcommarea dto, Storage area) {
        dto.setCaRequestId(Cobol.text(Field.alphanumeric(area, 0, 6, false), CS));
        dto.setCaReturnCode(Cobol.num(Field.zoned(area, 6, 2, 0, false, false, false), CS).intValue());
        dto.setCaCustomerNum(Cobol.num(Field.zoned(area, 8, 10, 0, false, false, false), CS).longValue());
        dto.setCaRequestSpecific(Cobol.text(Field.alphanumeric(area, 18, COMMAREA_LENGTH - 18, false), CS));
    }

    private static void copy(Lgacvs01Dfhcommarea dto, Storage area) {
        Cobol.move(dto.getCaRequestId() == null ? "" : dto.getCaRequestId(),
                Field.alphanumeric(area, 0, 6, false), CS);
        Cobol.move(number(dto.getCaReturnCode()), Field.zoned(area, 6, 2, 0, false, false, false), CS);
        Cobol.move(number(dto.getCaCustomerNum()), Field.zoned(area, 8, 10, 0, false, false, false), CS);
        Cobol.move(dto.getCaRequestSpecific() == null ? "" : dto.getCaRequestSpecific(),
                Field.alphanumeric(area, 18, COMMAREA_LENGTH - 18, false), CS);
    }

    private static BigDecimal number(Number value) {
        return value == null ? BigDecimal.ZERO : new BigDecimal(value.toString());
    }

    /** The task ended (an abend): unwinds the program. */
    private static final class TaskEnded extends RuntimeException {
        private static final long serialVersionUID = 1L;
    }

    public Lgacdb01Dfhcommarea handleLink(Lgacdb01Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request);
        region.run(task, PROGRAM, this::runTask);
        return request;
    }

    public Lgacdb01Dfhcommarea handleLink(Lgacdb01Dfhcommarea request, byte[] area) {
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
