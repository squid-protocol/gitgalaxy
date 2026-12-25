package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.cobolrt.sql.DetSql;
import com.gitgalaxy.modernized.dto.contract.LgstsqDfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgupdb01Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgupvs01Dfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.errorlog.CaErrorMsg;
import com.gitgalaxy.modernized.errorlog.LgupErrorMsg;
import com.gitgalaxy.modernized.policy.PolicyUpdate.Endowment;
import com.gitgalaxy.modernized.policy.PolicyUpdate.House;
import com.gitgalaxy.modernized.policy.PolicyUpdate.Motor;
import com.gitgalaxy.modernized.policy.PolicyUpdate.Policy;
import com.gitgalaxy.modernized.policy.PolicyUpdate.RequestType;
import com.gitgalaxy.modernized.policy.PolicyUpdate.ReturnCode;
import com.gitgalaxy.modernized.repository.db2.EndowmentRepository;
import com.gitgalaxy.modernized.repository.db2.HouseRepository;
import com.gitgalaxy.modernized.repository.db2.MotorRepository;
import com.gitgalaxy.modernized.repository.db2.PolicyRepository;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.function.BiFunction;
import org.springframework.stereotype.Service;

/**
 * LGUPDB01, the update-policy database service: lock the POLICY row with a cursor, refuse a request whose
 * last-changed stamp is stale, rewrite the endowment, house or motor row and then the policy row, and hand the request
 * to LGUPVS01 for the VSAM file.
 */
@Service
public class Lgupdb01Service {

    static final String PROGRAM = "LGUPDB01";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final int COMMAREA_LENGTH = 32500;
    private static final int LGUPVS01_LENGTH = 225;
    private static final long ABSTIME_DIGITS = 100_000_000L;  // WS-ABSTIME PIC S9(8) COMP keeps eight digits

    private final PolicyRepository policies;
    private final EndowmentRepository endowments;
    private final HouseRepository houses;
    private final MotorRepository motors;
    private byte[] lastLinkBytes;

    public Lgupdb01Service(PolicyRepository policies, EndowmentRepository endowments, HouseRepository houses,
            MotorRepository motors) {
        this.policies = policies;
        this.endowments = endowments;
        this.houses = houses;
        this.motors = motors;
    }

    /** The rules of one update. An SQL port answers the statement's SQLCODE. */
    static final class PolicyUpdateTransaction {

        interface Request {
            String requestId();

            String customerNumber();

            String policyNumber();

            String lastChanged();

            void answer(ReturnCode code);

            Policy policy();

            Endowment endowment();

            House house();

            Motor motor();
        }

        /** POLICY_CURSOR: the one row, locked for update. */
        interface LockedPolicy {
            int open();

            Fetched fetch();

            /** UPDATE ... WHERE CURRENT OF, stamping LASTCHANGED; its SQLCODE is never looked at. */
            void rewrite(Policy policy);

            int close();
        }

        record Fetched(int sqlcode, String lastChanged) {
        }

        interface Database {
            LockedPolicy lockedPolicy();

            int update(Endowment endowment);

            int update(House house);

            int update(Motor motor);

            /** Read the new LASTCHANGED stamp into the request. */
            int readLastChanged();

            void rollback();
        }

        interface Lgupvs01Program {
            void link();
        }

        interface Incidents {
            void statementFailed(String customer, String policy, String statement, int sqlcode);

            void noCommarea();

            RuntimeException abend(String code);
        }

        interface Ports extends Database, Lgupvs01Program, Incidents {
        }

        private final Request request;
        private final Ports ports;
        private final String customer;
        private final String policy;

        private PolicyUpdateTransaction(Request request, Ports ports) {
            this.request = request;
            this.ports = ports;
            this.customer = request.customerNumber();
            this.policy = request.policyNumber();
        }

        static void run(int calen, Request request, Ports ports) {
            if (calen == 0) {
                ports.noCommarea();
                throw ports.abend("LGCA");
            }
            request.answer(ReturnCode.OK);
            new PolicyUpdateTransaction(request, ports).update();
        }

        private void update() {
            LockedPolicy locked = ports.lockedPolicy();
            int opened = locked.open();
            if (opened != 0) {
                fail(" OPEN   PCURSOR ", opened);
                return;
            }
            request.answer(ReturnCode.OK);
            Fetched row = locked.fetch();
            if (row.sqlcode() == 100) {
                request.answer(ReturnCode.NOT_FOUND);
            } else if (row.sqlcode() != 0) {
                fail(" FETCH  ROW     ", row.sqlcode());
            } else if (!request.lastChanged().equals(row.lastChanged())) {
                request.answer(ReturnCode.CHANGED_SINCE_READ);
            } else if (rewriteCover()) {
                rewritePolicy(locked);
            } else {
                close(locked);  // the close answers 00 over the cover's 01 or 90
                return;
            }
            if (close(locked)) {
                ports.link();
            }
        }

        /** The endowment, house or motor row; a request of no such type rewrites none. */
        private boolean rewriteCover() {
            RequestType type = RequestType.of(request.requestId());
            if (type == null) {
                return true;
            }
            int sqlcode = switch (type) {
                case ENDOWMENT -> ports.update(request.endowment());
                case HOUSE -> ports.update(request.house());
                case MOTOR -> ports.update(request.motor());
            };
            if (sqlcode == 0) {
                return true;
            }
            if (sqlcode == 100) {
                request.answer(ReturnCode.NOT_FOUND);
            } else {
                fail(" UPDATE " + switch (type) {
                    case ENDOWMENT -> "ENDOW   ";
                    case HOUSE -> "HOUSE   ";
                    case MOTOR -> "MOTOR   ";
                }, sqlcode);
            }
            return false;
        }

        private void rewritePolicy(LockedPolicy locked) {
            locked.rewrite(request.policy());
            int sqlcode = ports.readLastChanged();
            if (sqlcode != 0) {
                ports.rollback();
                fail(" UPDATE POLICY  ", sqlcode);
            }
        }

        /** CLOSE-PCURSOR: a close that works answers 00 over whatever was answered; a failed one ends the request. */
        private boolean close(LockedPolicy locked) {
            int sqlcode = locked.close();
            if (sqlcode == 0 || sqlcode == -501) {
                request.answer(ReturnCode.OK);
                return sqlcode == 0;
            }
            fail(" CLOSE  PCURSOR ", sqlcode);
            return false;
        }

        private void fail(String statement, int sqlcode) {
            request.answer(ReturnCode.DATABASE_ERROR);
            ports.statementFailed(customer, policy, statement, sqlcode);
        }
    }

    /** One task of the program: the request its COMMAREA holds, answered in the COMMAREA. */
    public void runTask(CicsTask task) {
        boolean truncBinary = Cobol.swapTruncBinary(true);  // TRUNC(STD), NUMPROC(NOPFD)
        boolean numprocPfd = Cobol.swapNumprocPfd(false);
        try {
            Request request = new Request(task);
            try {
                request.binding.run(() -> PolicyUpdateTransaction.run(request.eibcalen(), request, request));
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

    private final class Request implements PolicyUpdateTransaction.Request, PolicyUpdateTransaction.Ports {

        private final CicsTask task;
        private final Storage area = blankCommarea();
        private final Field sqlca = Field.group(sqlca(), 0, 136);
        private final CommareaBinding binding;

        Request(CicsTask task) {
            this.task = task;
            binding = CommareaBinding.of(task, area, CS)
                    .typed(Lgupdb01Dfhcommarea.class, COMMAREA_LENGTH,
                            Lgupdb01Service::write, Lgupdb01Service::read)
                    .bind();
        }

        /** EIBCALEN as the program reads it: an S9(4) halfword that keeps four digits (32500 reads as 2500). */
        int eibcalen() {
            return binding.calen() % 10_000;
        }

        // ---- the COMMAREA ----------------------------------------------------------------------------------

        private Field chars(int offset, int length) {
            return Field.alphanumeric(area, offset, length, false);
        }

        private Field digits(int offset, int length) {
            return Field.zoned(area, offset, length, 0, false, false, false);
        }

        /** A numeric field as its INTEGER host variable S9(9) COMP takes it. */
        private long integer(int offset, int length) {
            return num(hostInteger(digits(offset, length)));
        }

        /** A numeric field as its SMALLINT host variable S9(4) COMP takes it. */
        private long smallint(int offset, int length) {
            Field host = Field.binary(new Storage(2), 0, 4, 0, true, false);
            Cobol.move(digits(offset, length), host, CS);
            return num(host);
        }

        @Override
        public String requestId() {
            return text(chars(0, 6));
        }

        @Override
        public String customerNumber() {
            return text(digits(8, 10));
        }

        @Override
        public String policyNumber() {
            return text(digits(18, 10));
        }

        @Override
        public String lastChanged() {
            return text(chars(48, 26));
        }

        @Override
        public void answer(ReturnCode answer) {
            Cobol.move(answer.code(), digits(6, 2), CS);
        }

        @Override
        public Policy policy() {
            return new Policy(text(chars(28, 10)), text(chars(38, 10)), integer(74, 10), text(chars(84, 10)));
        }

        @Override
        public Endowment endowment() {
            return new Endowment(text(chars(100, 1)), text(chars(101, 1)), text(chars(102, 1)), text(chars(103, 10)),
                    smallint(113, 2), integer(115, 6), text(chars(121, 31)));
        }

        @Override
        public House house() {
            return new House(text(chars(100, 15)), smallint(115, 3), integer(118, 8), text(chars(126, 20)),
                    text(chars(146, 4)), text(chars(150, 8)));
        }

        @Override
        public Motor motor() {
            return new Motor(text(chars(100, 15)), text(chars(115, 15)), integer(130, 6), text(chars(136, 7)),
                    text(chars(143, 8)), smallint(151, 4), text(chars(155, 10)), integer(165, 6), integer(171, 6));
        }

        // ---- Db2 -------------------------------------------------------------------------------------------

        private int sqlcode() {
            return Cobol.num(Field.binary(sqlca.storage(), 12, 9, 0, true, true), CS).intValue();
        }

        private Map<String, Object> policyKey() {
            Map<String, Object> p = new HashMap<>();
            p.put("db2PolicynumInt", BigDecimal.valueOf(integer(18, 10)));
            return p;
        }

        @Override
        public PolicyUpdateTransaction.LockedPolicy lockedPolicy() {
            return new PolicyCursor();
        }

        private final class PolicyCursor implements PolicyUpdateTransaction.LockedPolicy {

            @Override
            public int open() {
                Map<String, Object> key = policyKey();
                key.put("db2CustomernumInt", BigDecimal.valueOf(integer(8, 10)));
                DetSql.open(sqlca, "LGUPDB01:255", "POLICY_CURSOR", true,
                        () -> policies.cursorPolicyCursorL128Lgupdb01(key), CS);
                return sqlcode();
            }

            @Override
            public PolicyUpdateTransaction.Fetched fetch() {
                Hosts h = new Hosts();  // six hosts, as the FETCH lists them; only LASTCHANGED is read back
                h.text(10);
                h.text(10);
                Field changed = h.text(26);
                h.integer();
                h.indicator();
                h.text(10);
                h.indicator();
                h.integer();
                h.indicator();
                Map<String, Object> found = DetSql.fetch(sqlca, "LGUPDB01:230", "POLICY_CURSOR", CS);
                if (found != null) {
                    h.into(sqlca, found);
                }
                return new PolicyUpdateTransaction.Fetched(sqlcode(), text(changed));
            }

            @Override
            public void rewrite(Policy policy) {
                Map<String, Object> p = new HashMap<>();
                p.put("caIssueDate", policy.issueDate());
                p.put("caExpiryDate", policy.expiryDate());
                p.put("db2BrokeridInt", BigDecimal.valueOf(policy.brokerId()));
                p.put("caBrokersref", policy.brokersRef());
                DetSql.updateCurrent(sqlca, "LGUPDB01:318", "POLICY_CURSOR", rowId -> {
                    p.put("ggRid", rowId);
                    return policies.updateL318Lgupdb01(p);
                }, CS);
            }

            @Override
            public int close() {
                DetSql.close(sqlca, "LGUPDB01:365", "POLICY_CURSOR", CS);
                return sqlcode();
            }
        }

        @Override
        public int readLastChanged() {
            Map<String, Object> key = policyKey();
            Map<String, Object> found = DetSql.selectOne(sqlca, "LGUPDB01:329",
                    () -> policies.selectL329Lgupdb01(key), CS);
            if (found != null) {
                DetSql.into(sqlca, found, "X", new Field[] {chars(48, 26)}, new Field[] {null}, null, CS);
            }
            return sqlcode();
        }

        @Override
        public int update(Endowment endowment) {
            Map<String, Object> p = policyKey();
            p.put("caEWithProfits", endowment.withProfits());
            p.put("caEEquities", endowment.equities());
            p.put("caEManagedFund", endowment.managedFund());
            p.put("caEFundName", endowment.fundName());
            p.put("db2ETermSint", BigDecimal.valueOf(endowment.term()));
            p.put("db2ESumassuredInt", BigDecimal.valueOf(endowment.sumAssured()));
            p.put("caELifeAssured", endowment.lifeAssured());
            DetSql.update(sqlca, "LGUPDB01:394", () -> endowments.updateL394Lgupdb01(p), true, CS);
            return sqlcode();
        }

        @Override
        public int update(House house) {
            Map<String, Object> p = policyKey();
            p.put("caHPropertyType", house.propertyType());
            p.put("db2HBedroomsSint", BigDecimal.valueOf(house.bedrooms()));
            p.put("db2HValueInt", BigDecimal.valueOf(house.value()));
            p.put("caHHouseName", house.houseName());
            p.put("caHHouseNumber", house.houseNumber());
            p.put("caHPostcode", house.postcode());
            DetSql.update(sqlca, "LGUPDB01:431", () -> houses.updateL431Lgupdb01(p), true, CS);
            return sqlcode();
        }

        @Override
        public int update(Motor motor) {
            Map<String, Object> p = policyKey();
            p.put("caMMake", motor.make());
            p.put("caMModel", motor.model());
            p.put("db2MValueInt", BigDecimal.valueOf(motor.value()));
            p.put("caMRegnumber", motor.regNumber());
            p.put("caMColour", motor.colour());
            p.put("db2MCcSint", BigDecimal.valueOf(motor.cc()));
            p.put("caMManufactured", motor.manufactured());
            p.put("db2MPremiumInt", BigDecimal.valueOf(motor.premium()));
            p.put("db2MAccidentsInt", BigDecimal.valueOf(motor.accidents()));
            DetSql.update(sqlca, "LGUPDB01:469", () -> motors.updateL469Lgupdb01(p), true, CS);
            return sqlcode();
        }

        @Override
        public void rollback() {
            int[] planned = task.planned("ROLLBACK", "-");
            if (planned[0] == 0) {
                task.rollback();
            } else {
                DetCics.resolveCondition(Map.of(), task, DetCics.condition(planned[0]), Map.of(), this::ended);
            }
        }

        // ---- LGUPVS01 --------------------------------------------------------------------------------------

        @Override
        public void link() {
            Field commarea = Field.group(area, 0, COMMAREA_LENGTH);
            Storage linked = Cobol.commarea(commarea, COMMAREA_LENGTH);
            Lgupvs01Dfhcommarea dto = new Lgupvs01Dfhcommarea();
            Lgupdb01Service.copy(linked, dto);
            String resp = task.link("LGUPVS01", dto, LGUPVS01_LENGTH, linked.bytes);
            if ("NORMAL".equals(resp)) {
                if (!task.linkAreaBack()) {
                    Lgupdb01Service.copy(dto, linked);
                }
                Cobol.commareaBack(linked, commarea);
            }
            checkLink(resp);
        }

        // ---- incidents -------------------------------------------------------------------------------------

        @Override
        public void statementFailed(String customer, String policy, String statement, int sqlcode) {
            report((date, time) -> LgupErrorMsg.statement(date, time, customer, policy, statement, sqlcode));
        }

        @Override
        public void noCommarea() {
            report((date, time) -> LgupErrorMsg.database(date, time, " NO COMMAREA RECEIVED", 0));  // no SQLCODE yet
        }

        private void report(BiFunction<String, String, LgupErrorMsg> messageAt) {
            long now = task.asktime() % ABSTIME_DIGITS;  // the 1900 date the source formats is kept
            LgupErrorMsg message = messageAt.apply(CicsTask.formatDate(now, "MMDDYYYY", ""),
                    CicsTask.formatTime(now, ""));
            log(message.line().getBytes(CS));
            if (eibcalen() > 0) {
                log(CaErrorMsg.of(area.bytes, eibcalen()).toBytes(CS));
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

    private static void write(Lgupdb01Dfhcommarea dto, Storage area) {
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

    private static void read(Lgupdb01Dfhcommarea dto, Storage area) {
        dto.setCaRequestId(Cobol.text(Field.alphanumeric(area, 0, 6, false), CS));
        dto.setCaReturnCode(Cobol.num(Field.zoned(area, 6, 2, 0, false, false, false), CS).intValue());
        dto.setCaCustomerNum(Cobol.num(Field.zoned(area, 8, 10, 0, false, false, false), CS).longValue());
        dto.setCaRequestSpecific(Cobol.text(Field.alphanumeric(area, 18, COMMAREA_LENGTH - 18, false), CS));
    }

    private static void copy(Lgupvs01Dfhcommarea dto, Storage area) {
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

    private static void copy(Storage area, Lgupvs01Dfhcommarea dto) {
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

    public Lgupdb01Dfhcommarea handleLink(Lgupdb01Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request);
        region.run(task, PROGRAM, this::runTask);
        return request;
    }

    public Lgupdb01Dfhcommarea handleLink(Lgupdb01Dfhcommarea request, byte[] area) {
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
