package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Funcs;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.cobolrt.sql.DetSql;
import com.gitgalaxy.modernized.dto.contract.Lgipdb01Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.LgstsqDfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.errorlog.CaErrorMsg;
import com.gitgalaxy.modernized.errorlog.LgipErrorMsg;
import com.gitgalaxy.modernized.policy.PolicyDetails.Commercial;
import com.gitgalaxy.modernized.policy.PolicyDetails.Common;
import com.gitgalaxy.modernized.policy.PolicyDetails.Endowment;
import com.gitgalaxy.modernized.policy.PolicyDetails.House;
import com.gitgalaxy.modernized.policy.PolicyDetails.Motor;
import com.gitgalaxy.modernized.policy.PolicyDetails.Peril;
import com.gitgalaxy.modernized.repository.db2.PolicyRepository;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.function.BiFunction;
import java.util.function.Supplier;
import org.springframework.stereotype.Service;

/**
 * GenApp's inquire-policy database service (CICS program LGIPDB01), LINKed with the LGCMAREA COMMAREA. The rules are
 * PolicyInquiry's; this class is its CICS entry and its adapters: the Db2 POLICY joins and cursors, the COMMAREA
 * layout and the incident report.
 */
@Service
public class Lgipdb01Service {

    static final String PROGRAM = "LGIPDB01";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final int COMMAREA_LENGTH = 32500;
    private static final long ABSTIME_DIGITS = 100_000_000L;  // WS-ABSTIME PIC S9(8) COMP keeps eight digits
    /** Each statement's place in the program (a planned SQL fault is planned there). */
    private static final String ENDOWMENT_SELECT = "LGIPDB01:330";
    private static final String HOUSE_SELECT = "LGIPDB01:444";
    private static final String MOTOR_SELECT = "LGIPDB01:532";
    private static final String COMMERCIAL_SELECT = "LGIPDB01:631";
    private static final String COMMERCIAL_BY_POLICY_SELECT = "LGIPDB01:734";

    private final PolicyRepository policies;
    private byte[] lastLinkBytes;

    public Lgipdb01Service(PolicyRepository policies) {
        this.policies = policies;
    }

    /** Answer a policy inquiry: one policy of a customer, or the commercial policies of a customer or postcode. */
    static final class PolicyInquiry {

        /** The header and trailer a full answer needs beside its policy (WS-CA-HEADERTRAILER-LEN). */
        private static final int HEADER_AND_TRAILER = 33;
        private static final int ENDOWMENT_LENGTH = 124;
        private static final int HOUSE_LENGTH = 130;
        private static final int MOTOR_LENGTH = 137;
        private static final int COMMERCIAL_LENGTH = 1174;
        private static final int ROWS_PER_CUSTOMER = 20;

        /** What the end marker follows. */
        enum Section { HOUSE, MOTOR, COMMERCIAL }

        record EndowmentRow(Common common, Endowment endowment, String padding, Long paddingLength) {
        }

        record HouseRow(Common common, House house) {
        }

        record MotorRow(Common common, Motor motor) {
        }

        record CommercialRow(long customer, long policy, Common common, Commercial commercial) {
        }

        /** A statement's SQLCODE and, when it is zero, its row. */
        record Read<T>(int sqlcode, T row) {
        }

        interface Request {
            String requestId();

            String customerNumber();

            String policyNumber();

            void answer(String returnCode);

            void customer(long number);

            void policy(long number);

            void common(Common common);

            void endowment(Endowment endowment);

            /** The variable-length text after the endowment's fixed part. */
            void padding(String text);

            /** "FINAL" at this (1-based) place of the endowment's padding area. */
            void endEndowment(int position);

            void house(House house);

            void motor(Motor motor);

            void commercial(Commercial commercial);

            /** "FINAL" after that section. */
            void end(Section section);
        }

        interface Cursor {
            int open();

            Read<CommercialRow> fetch();

            int close();
        }

        interface PolicyTables {
            Read<EndowmentRow> endowment();

            Read<HouseRow> house();

            Read<MotorRow> motor();

            Read<CommercialRow> commercial();

            /** By the policy number alone: any customer's. */
            Read<CommercialRow> commercialByPolicy();

            Cursor commercialsOfCustomer();

            Cursor commercialsAtPostcode();
        }

        interface Incidents {
            void statementFailed(String customer, String policy, String statement, int sqlcode);

            void noCommarea();

            RuntimeException abend(String code);
        }

        interface Ports extends PolicyTables, Incidents {
        }

        static void run(int calen, Request request, Ports ports) {
            if (calen == 0) {
                ports.noCommarea();
                throw ports.abend("LGCA");
            }
            request.answer("00");
            new Inquiry(calen, request, ports, request.customerNumber(), request.policyNumber()).run();
        }

        /** One inquiry; the numbers are the request's, kept for the error report. */
        private record Inquiry(int calen, Request request, Ports ports, String customer, String policy) {

            void run() {
                switch (request.requestId()) {
                    case "01IEND" -> endowment();
                    case "01IHOU" -> one(ports.house(), " SELECT HOUSE ", HOUSE_LENGTH, this::house);
                    case "01IMOT" -> one(ports.motor(), " SELECT MOTOR ", MOTOR_LENGTH, this::motor);
                    case "01ICOM" -> one(ports.commercial(), " SELECT Commercial ", COMMERCIAL_LENGTH,
                            row -> commercial(row.common(), row.commercial()));
                    case "02ICOM" -> one(ports.commercialByPolicy(), " SELECT Commercial ", COMMERCIAL_LENGTH,
                            row -> {
                                request.customer(row.customer());
                                commercial(row.common(), row.commercial());
                            });
                    case "03ICOM" -> list(ports.commercialsOfCustomer(), ROWS_PER_CUSTOMER + 1);
                    case "05ICOM" -> list(ports.commercialsAtPostcode(), Integer.MAX_VALUE);  // no limit
                    default -> request.answer("99");
                }
            }

            private interface Answer<T> {
                void write(T row);
            }

            /** A single-row inquiry: the row, when the COMMAREA has room for that kind of policy. */
            private <T> void one(Read<T> read, String statement, int length, Answer<T> answer) {
                if (found(read, statement) && fits(HEADER_AND_TRAILER + length)) {
                    answer.write(read.row());
                }
            }

            private boolean found(Read<?> read, String statement) {
                if (read.sqlcode() == 0) {
                    return true;
                }
                if (read.sqlcode() == 100) {
                    request.answer("01");
                } else {
                    fail("90", statement, read.sqlcode());
                }
                return false;
            }

            private boolean fits(int required) {
                if (calen < required) {
                    request.answer("98");
                    return false;
                }
                return true;
            }

            private void fail(String returnCode, String statement, int sqlcode) {
                request.answer(returnCode);
                ports.statementFailed(customer, policy, statement, sqlcode);
            }

            private void endowment() {
                Read<EndowmentRow> read = ports.endowment();
                if (!found(read, " SELECT ENDOW ")) {
                    return;
                }
                EndowmentRow row = read.row();
                int extra = row.paddingLength() == null ? 0 : row.paddingLength().intValue();
                // WS-REQUIRED-CA-LEN and END-POLICY-POS are S9(4): they keep four digits
                if (!fits((HEADER_AND_TRAILER + ENDOWMENT_LENGTH + extra) % 10_000)) {
                    return;
                }
                request.common(row.common());
                request.endowment(row.endowment());
                if (row.padding() != null) {
                    request.padding(row.padding().substring(0, Math.min(extra, row.padding().length())));
                }
                request.endEndowment((1 + extra) % 10_000);
            }

            private void house(HouseRow row) {
                request.common(row.common());
                request.house(row.house());
                request.end(Section.HOUSE);
            }

            private void motor(MotorRow row) {
                request.common(row.common());
                request.motor(row.motor());
                request.end(Section.MOTOR);
            }

            private void commercial(Common common, Commercial commercial) {
                request.common(common);
                request.commercial(commercial);
                request.end(Section.COMMERCIAL);
            }

            /**
             * Every row of the cursor, each written over the one before: the caller sees the last. A fetch that keeps
             * failing keeps being fetched, as in the source (the loop ends on a positive SQLCODE only).
             */
            private void list(Cursor cursor, int most) {
                int sqlcode = cursor.open();
                if (sqlcode != 0) {
                    fail("89", " SELECT Commercial ", sqlcode);
                    return;
                }
                int rows = 0;
                do {
                    Read<CommercialRow> read = cursor.fetch();
                    sqlcode = read.sqlcode();
                    if (sqlcode == 0) {
                        CommercialRow row = read.row();
                        request.customer(row.customer());
                        request.policy(row.policy());
                        request.common(row.common());
                        request.commercial(row.commercial());
                        if (++rows == most) {
                            break;
                        }
                    }
                } while (sqlcode <= 0);
                sqlcode = cursor.close();
                if (sqlcode != 0) {
                    fail("88", " SELECT Commercial ", sqlcode);
                }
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
                request.binding.run(() -> PolicyInquiry.run(request.eibcalen(), request, request));
                if (!task.ended()) {
                    request.binding.toCaller();
                    task.returnTransid(null, null);
                }
            } catch (TaskEnded e) {
                // the task ended
            }
        } finally {
            DetSql.closeAll();  // a task's cursors are its own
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

    /** DB2-CUSTOMERNUM-INT and DB2-POLICYNUM-INT are S9(9) COMP: a ten-digit number's last nine digits. */
    private static Field hostInteger(Field number) {
        Field host = Field.binary(new Storage(4), 0, 9, 0, true, false);
        Cobol.move(number, host, CS);
        return host;
    }

    /** The host variables of one statement, in INTO order, as INITIALIZE leaves them. */
    private static final class Hosts {
        private final List<Field> fields = new ArrayList<>();
        private final List<Field> indicators = new ArrayList<>();
        private final StringBuilder kinds = new StringBuilder();

        Field text(int length) {
            Storage s = new Storage(length);
            Arrays.fill(s.bytes, " ".getBytes(CS)[0]);
            return add(Field.alphanumeric(s, 0, length, false), 'X', null);
        }

        Field integer() {
            return add(Field.binary(new Storage(4), 0, 9, 0, true, false), 'N', null);
        }

        Field smallint() {
            return add(Field.binary(new Storage(2), 0, 4, 0, true, false), 'N', null);
        }

        /** The host just declared takes a NULL: its indicator. */
        Field indicator() {
            Field indicator = Field.binary(new Storage(2), 0, 4, 0, true, false);
            indicators.set(indicators.size() - 1, indicator);
            return indicator;
        }

        private Field add(Field field, char kind, Field indicator) {
            fields.add(field);
            indicators.add(indicator);
            kinds.append(kind);
            return field;
        }

        void into(Field sqlca, Map<String, Object> row) {
            DetSql.into(sqlca, row, kinds.toString(), fields.toArray(new Field[0]), new Field[fields.size()],
                    indicators.toArray(new Field[0]), CS);
        }
    }

    private static String text(Field field) {
        return Cobol.text(field, CS);
    }

    private static long num(Field field) {
        return Cobol.num(field, CS).longValue();
    }

    private static boolean isNull(Field indicator) {
        return num(indicator) == -1;
    }

    private final class Request implements PolicyInquiry.Request, PolicyInquiry.Ports {

        private final CicsTask task;
        private final Storage area = blankCommarea();
        private final Field requestId = Field.alphanumeric(area, 0, 6, false);
        private final Field returnCode = Field.zoned(area, 6, 2, 0, false, false, false);
        private final Field customerNumber = Field.zoned(area, 8, 10, 0, false, false, false);
        private final Field policyNumber = Field.zoned(area, 18, 10, 0, false, false, false);
        private final Field postcode = Field.alphanumeric(area, 355, 8, false);
        private final Field sqlca = Field.group(sqlca(), 0, 136);
        private final CommareaBinding binding;

        Request(CicsTask task) {
            this.task = task;
            binding = CommareaBinding.of(task, area, CS)
                    .typed(Lgipdb01Dfhcommarea.class, COMMAREA_LENGTH,
                            Lgipdb01Service::write, Lgipdb01Service::read)
                    .bind();
        }

        /**
         * EIBCALEN as the program reads it: an S9(4) halfword that keeps four digits, so a 32500-byte COMMAREA reads
         * as 2500, and a long endowment then does not fit.
         */
        int eibcalen() {
            return binding.calen() % 10_000;
        }

        // ---- the COMMAREA ----------------------------------------------------------------------------------

        @Override
        public String requestId() {
            return Funcs.upperCase(text(requestId));
        }

        @Override
        public String customerNumber() {
            return text(customerNumber);
        }

        @Override
        public String policyNumber() {
            return text(policyNumber);
        }

        @Override
        public void answer(String code) {
            Cobol.move(code, returnCode, CS);
        }

        @Override
        public void customer(long number) {
            Cobol.move(BigDecimal.valueOf(number), customerNumber, CS);
        }

        @Override
        public void policy(long number) {
            Cobol.move(BigDecimal.valueOf(number), policyNumber, CS);
        }

        @Override
        public void common(Common common) {
            put(28, common.text());
        }

        @Override
        public void endowment(Endowment endowment) {
            put(100, endowment.text());
        }

        @Override
        public void padding(String text) {
            put(152, text);
        }

        @Override
        public void endEndowment(int position) {
            put(151 + position, "FINAL");
        }

        @Override
        public void house(House house) {
            put(100, house.text());
        }

        @Override
        public void motor(Motor motor) {
            put(100, motor.text());
        }

        @Override
        public void commercial(Commercial commercial) {
            put(100, commercial.text());
        }

        @Override
        public void end(PolicyInquiry.Section section) {
            put(switch (section) {
                case HOUSE -> 158;
                case MOTOR -> 177;
                case COMMERCIAL -> 1202;
            }, "FINAL");
        }

        private void put(int offset, String value) {
            if (!value.isEmpty()) {
                Cobol.move(value, Field.alphanumeric(area, offset, value.length(), false), CS);
            }
        }

        // ---- Db2 -------------------------------------------------------------------------------------------

        private int sqlcode() {
            return Cobol.num(Field.binary(sqlca.storage(), 12, 9, 0, true, true), CS).intValue();
        }

        private Map<String, Object> customerKey() {
            Map<String, Object> p = new HashMap<>();
            p.put("db2CustomernumInt", DetSql.numIn(hostInteger(customerNumber), CS));
            return p;
        }

        private Map<String, Object> policyKey() {
            Map<String, Object> p = new HashMap<>();
            p.put("db2PolicynumInt", DetSql.numIn(hostInteger(policyNumber), CS));
            return p;
        }

        private Map<String, Object> bothKeys() {
            Map<String, Object> p = customerKey();
            p.putAll(policyKey());
            return p;
        }

        /** SELECT INTO the hosts; the row is read from them when the SQLCODE is zero. */
        private <T> PolicyInquiry.Read<T> select(String at, Supplier<Map<String, Object>> statement, Hosts hosts,
                Supplier<T> row) {
            Map<String, Object> found = DetSql.selectOne(sqlca, at, statement, CS);
            if (found != null) {
                hosts.into(sqlca, found);
            }
            int code = sqlcode();
            return new PolicyInquiry.Read<>(code, code == 0 ? row.get() : null);
        }

        @Override
        public PolicyInquiry.Read<PolicyInquiry.EndowmentRow> endowment() {
            Hosts h = new Hosts();
            Supplier<Common> common = common(h);
            Field withProfits = h.text(1);
            Field equities = h.text(1);
            Field managedFund = h.text(1);
            Field fundName = h.text(10);
            Field term = h.smallint();
            Field sumAssured = h.integer();
            Field lifeAssured = h.text(31);
            Field padding = h.text(32611);
            Field paddingNull = h.indicator();
            Field paddingLength = h.integer();
            Field lengthNull = h.indicator();
            Map<String, Object> key = bothKeys();
            return select(ENDOWMENT_SELECT, () -> policies.selectL330Lgipdb01(key), h,
                    () -> new PolicyInquiry.EndowmentRow(common.get(),
                            new Endowment(text(withProfits), text(equities), text(managedFund), text(fundName),
                                    num(term), num(sumAssured), text(lifeAssured)),
                            isNull(paddingNull) ? null : text(padding),
                            isNull(lengthNull) ? null : num(paddingLength)));
        }

        /** The POLICY columns every single-policy SELECT starts with; three of them may be NULL. */
        private Supplier<Common> common(Hosts h) {
            Field issued = h.text(10);
            Field expires = h.text(10);
            Field changed = h.text(26);
            Field brokerId = h.integer();
            h.indicator();  // a NULL leaves the host as INITIALIZE left it
            Field brokersRef = h.text(10);
            h.indicator();
            Field payment = h.integer();
            h.indicator();
            return () -> new Common(text(issued), text(expires), text(changed), num(brokerId), text(brokersRef),
                    num(payment));
        }

        @Override
        public PolicyInquiry.Read<PolicyInquiry.HouseRow> house() {
            Hosts h = new Hosts();
            Supplier<Common> common = common(h);
            Field type = h.text(15);
            Field bedrooms = h.smallint();
            Field value = h.integer();
            Field name = h.text(20);
            Field number = h.text(4);
            Field zip = h.text(8);
            Map<String, Object> key = bothKeys();
            return select(HOUSE_SELECT, () -> policies.selectL444Lgipdb01(key), h,
                    () -> new PolicyInquiry.HouseRow(common.get(), new House(text(type), num(bedrooms), num(value),
                            text(name), text(number), text(zip))));
        }

        @Override
        public PolicyInquiry.Read<PolicyInquiry.MotorRow> motor() {
            Hosts h = new Hosts();
            Supplier<Common> common = common(h);
            Field make = h.text(15);
            Field model = h.text(15);
            Field value = h.integer();
            Field regNumber = h.text(7);
            Field colour = h.text(8);
            Field cc = h.smallint();
            Field manufactured = h.text(10);
            Field premium = h.integer();
            Field accidents = h.integer();
            Map<String, Object> key = bothKeys();
            return select(MOTOR_SELECT, () -> policies.selectL532Lgipdb01(key), h,
                    () -> new PolicyInquiry.MotorRow(common.get(), new Motor(text(make), text(model), num(value),
                            text(regNumber), text(colour), num(cc), text(manufactured), num(premium),
                            num(accidents))));
        }

        /**
         * A COMMERCIAL row's columns: the request, start and renewal dates answer as the last-changed, issue and
         * expiry dates, and the broker's fields are left empty.
         */
        private Supplier<PolicyInquiry.CommercialRow> commercialColumns(Hosts h, Field customer, Field policy) {
            Field requested = h.text(26);
            Field starts = h.text(10);
            Field renews = h.text(10);
            Field address = h.text(255);
            Field zip = h.text(8);
            Field latitude = h.text(11);
            Field longitude = h.text(11);
            Field insured = h.text(255);
            Field type = h.text(255);
            Supplier<Peril> fire = peril(h);
            Supplier<Peril> crime = peril(h);
            Supplier<Peril> flood = peril(h);
            Supplier<Peril> weather = peril(h);
            Field status = h.smallint();
            Field rejection = h.text(255);
            return () -> new PolicyInquiry.CommercialRow(customer == null ? 0 : num(customer),
                    policy == null ? 0 : num(policy),
                    new Common(text(starts), text(renews), text(requested), 0, "", 0),
                    new Commercial(text(address), text(zip), text(latitude), text(longitude), text(insured),
                            text(type), fire.get(), crime.get(), flood.get(), weather.get(), num(status),
                            text(rejection)));
        }

        private Supplier<Peril> peril(Hosts h) {
            Field peril = h.smallint();
            Field premium = h.integer();
            return () -> new Peril(num(peril), num(premium));
        }

        @Override
        public PolicyInquiry.Read<PolicyInquiry.CommercialRow> commercial() {
            Hosts h = new Hosts();
            Supplier<PolicyInquiry.CommercialRow> row = commercialColumns(h, null, null);
            Map<String, Object> key = bothKeys();
            return select(COMMERCIAL_SELECT, () -> policies.selectL631Lgipdb01(key), h, row);
        }

        @Override
        public PolicyInquiry.Read<PolicyInquiry.CommercialRow> commercialByPolicy() {
            Hosts h = new Hosts();
            Field customer = h.integer();
            Supplier<PolicyInquiry.CommercialRow> row = commercialColumns(h, customer, null);
            Map<String, Object> key = policyKey();
            return select(COMMERCIAL_BY_POLICY_SELECT, () -> policies.selectL734Lgipdb01(key), h, row);
        }

        @Override
        public PolicyInquiry.Cursor commercialsOfCustomer() {
            return cursor("CUST_CURSOR", "LGIPDB01:840", "LGIPDB01:865", "LGIPDB01:852",
                    () -> policies.cursorCustCursorL89Lgipdb01(customerKey()));
        }

        @Override
        public PolicyInquiry.Cursor commercialsAtPostcode() {
            return cursor("ZIP_CURSOR", "LGIPDB01:923", "LGIPDB01:947", "LGIPDB01:935", () -> {
                Map<String, Object> p = new HashMap<>();
                p.put("caBPostcode", DetSql.charIn(postcode, CS));
                return policies.cursorZipCursorL120Lgipdb01(p);
            });
        }

        /** A cursor over COMMERCIAL joined to POLICY; its rows start with the customer and policy numbers. */
        private PolicyInquiry.Cursor cursor(String name, String openAt, String fetchAt, String closeAt,
                Supplier<List<Map<String, Object>>> query) {
            Hosts h = new Hosts();
            Field customer = h.integer();
            Field policy = h.integer();
            Supplier<PolicyInquiry.CommercialRow> row = commercialColumns(h, customer, policy);
            return new PolicyInquiry.Cursor() {
                @Override
                public int open() {
                    DetSql.open(sqlca, openAt, name, query, CS);
                    return sqlcode();
                }

                @Override
                public PolicyInquiry.Read<PolicyInquiry.CommercialRow> fetch() {
                    Map<String, Object> found = DetSql.fetch(sqlca, fetchAt, name, CS);
                    if (found != null) {
                        h.into(sqlca, found);
                    }
                    int code = sqlcode();
                    return new PolicyInquiry.Read<>(code, code == 0 ? row.get() : null);
                }

                @Override
                public int close() {
                    DetSql.close(sqlca, closeAt, name, CS);
                    return sqlcode();
                }
            };
        }

        // ---- incidents -------------------------------------------------------------------------------------

        @Override
        public void statementFailed(String customer, String policy, String statement, int sqlcode) {
            report((date, time) -> LgipErrorMsg.statement(date, time, customer, policy, statement, sqlcode));
        }

        @Override
        public void noCommarea() {
            report((date, time) -> LgipErrorMsg.database(date, time, " NO COMMAREA RECEIVED", 0));  // no SQLCODE yet
        }

        private void report(BiFunction<String, String, LgipErrorMsg> messageAt) {
            long now = task.asktime() % ABSTIME_DIGITS;  // the 1900 date the source formats is kept
            LgipErrorMsg message = messageAt.apply(CicsTask.formatDate(now, "MMDDYYYY", ""),
                    CicsTask.formatTime(now, ""));
            log(message.line().getBytes(CS));
            if (eibcalen() > 0) {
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

    private static void write(Lgipdb01Dfhcommarea dto, Storage area) {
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

    private static void read(Lgipdb01Dfhcommarea dto, Storage area) {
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

    public Lgipdb01Dfhcommarea handleLink(Lgipdb01Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request);
        region.run(task, PROGRAM, this::runTask);
        return request;
    }

    public Lgipdb01Dfhcommarea handleLink(Lgipdb01Dfhcommarea request, byte[] area) {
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
