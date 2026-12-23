package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.cobolrt.sql.DetSql;
import com.gitgalaxy.modernized.dto.contract.LgstsqDfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgapdb01Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgapvs01Dfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.errorlog.CaErrorMsg;
import com.gitgalaxy.modernized.errorlog.LgapErrorMsg;
import com.gitgalaxy.modernized.policy.PolicyAdd.Commercial;
import com.gitgalaxy.modernized.policy.PolicyAdd.Cover;
import com.gitgalaxy.modernized.policy.PolicyAdd.Endowment;
import com.gitgalaxy.modernized.policy.PolicyAdd.House;
import com.gitgalaxy.modernized.policy.PolicyAdd.Motor;
import com.gitgalaxy.modernized.policy.PolicyAdd.Policy;
import com.gitgalaxy.modernized.policy.PolicyAdd.RequestType;
import com.gitgalaxy.modernized.policy.PolicyAdd.ReturnCode;
import com.gitgalaxy.modernized.repository.db2.CommercialRepository;
import com.gitgalaxy.modernized.repository.db2.Db2ValuesRepository;
import com.gitgalaxy.modernized.repository.db2.EndowmentRepository;
import com.gitgalaxy.modernized.repository.db2.HouseRepository;
import com.gitgalaxy.modernized.repository.db2.MotorRepository;
import com.gitgalaxy.modernized.repository.db2.PolicyRepository;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;
import java.util.function.BiFunction;
import java.util.function.IntSupplier;
import org.springframework.stereotype.Service;

/**
 * LGAPDB01, the add-policy database service: insert the POLICY row, take the number and stamp Db2 gave it, insert the
 * endowment, house, motor or commercial row, and hand the request to LGAPVS01 for the VSAM file.
 */
@Service
public class Lgapdb01Service {

    static final String PROGRAM = "LGAPDB01";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final int COMMAREA_LENGTH = 32500;
    private static final int PADDING_LIMIT = 3900;  // WS-VARY-CHAR
    private static final long ABSTIME_DIGITS = 100_000_000L;  // WS-ABSTIME PIC S9(8) COMP keeps eight digits

    private final PolicyRepository policies;
    private final Db2ValuesRepository values;
    private final EndowmentRepository endowments;
    private final HouseRepository houses;
    private final MotorRepository motors;
    private final CommercialRepository commercials;
    private byte[] lastLinkBytes;

    public Lgapdb01Service(PolicyRepository policies, Db2ValuesRepository values, EndowmentRepository endowments,
            HouseRepository houses, MotorRepository motors, CommercialRepository commercials) {
        this.policies = policies;
        this.values = values;
        this.endowments = endowments;
        this.houses = houses;
        this.motors = motors;
        this.commercials = commercials;
    }

    /** The rules of one new policy. An SQL port answers the statement's SQLCODE. */
    static final class PolicyAddTransaction {

        private static final int FOREIGN_KEY = -530;  // no such customer

        interface Request {
            String requestId();

            String customerNumber();

            /** CA-POLICY-NUM as the request now holds it. */
            String policyNumber();

            void answer(ReturnCode code);

            Policy policy();

            /** {@code extra} characters of the request lie past the endowment's own fields. */
            Endowment endowment(int extra);

            House house();

            Motor motor();

            Commercial commercial();
        }

        interface Database {
            int insert(RequestType type, Policy policy);

            /** Put the number Db2 gave the new POLICY row into the request. */
            void assignPolicyNumber();

            /** Put the new row's LASTCHANGED stamp into the request. */
            void readLastChanged();

            int insert(Endowment endowment);

            int insert(House house);

            int insert(Motor motor);

            int insert(Commercial commercial);
        }

        interface Lgapvs01Program {
            void link();
        }

        interface Incidents {
            void statementFailed(String customer, String policy, String statement, int sqlcode);

            void noCommarea();

            RuntimeException abend(String code);
        }

        interface Ports extends Database, Lgapvs01Program, Incidents {
        }

        static void run(int calen, Request request, Ports ports) {
            if (calen == 0) {
                ports.noCommarea();
                throw ports.abend("LGCA");
            }
            request.answer(ReturnCode.OK);
            String customer = request.customerNumber();
            RequestType type = RequestType.of(request.requestId());
            if (type == null) {
                request.answer(ReturnCode.UNKNOWN_REQUEST);
                return;
            }
            if (calen < type.requiredLength()) {
                request.answer(ReturnCode.TOO_SHORT);
                return;
            }
            int inserted = ports.insert(type, request.policy());
            if (inserted != 0) {
                request.answer(inserted == FOREIGN_KEY ? ReturnCode.UNKNOWN_CUSTOMER : ReturnCode.DATABASE_ERROR);
                ports.statementFailed(customer, "", " INSERT POLICY  ", inserted);
                return;
            }
            ports.assignPolicyNumber();
            String policy = request.policyNumber();
            ports.readLastChanged();  // its SQLCODE is never looked at

            int sqlcode = switch (type) {
                case ENDOWMENT -> ports.insert(request.endowment(calen - type.requiredLength()));
                case HOUSE -> ports.insert(request.house());
                case MOTOR -> ports.insert(request.motor());
                case COMMERCIAL -> ports.insert(request.commercial());
            };
            if (sqlcode != 0) {
                request.answer(ReturnCode.DATABASE_ERROR);
                ports.statementFailed(customer, policy, switch (type) {
                    case ENDOWMENT -> " INSERT ENDOW   ";
                    case HOUSE -> " INSERT HOUSE   ";
                    case MOTOR -> " INSERT MOTOR   ";
                    case COMMERCIAL -> " INSERT COMMER  ";
                }, sqlcode);
                throw ports.abend("LGSQ");  // backs the POLICY row out
            }
            ports.link();
        }
    }

    /** One task of the program: the request its COMMAREA holds, answered in the COMMAREA. */
    public void runTask(CicsTask task) {
        boolean truncBinary = Cobol.swapTruncBinary(true);  // TRUNC(STD), NUMPROC(NOPFD)
        boolean numprocPfd = Cobol.swapNumprocPfd(false);
        try {
            Request request = new Request(task);
            try {
                request.binding.run(() -> PolicyAddTransaction.run(request.eibcalen(), request, request));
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

    private static String text(Field field) {
        return Cobol.text(field, CS);
    }

    private static long num(Field field) {
        return Cobol.num(field, CS).longValue();
    }

    private final class Request implements PolicyAddTransaction.Request, PolicyAddTransaction.Ports {

        private final CicsTask task;
        private final Storage area = blankCommarea();
        private final Field sqlca = Field.group(sqlca(), 0, 136);
        private final Field policyNum = Field.binary(new Storage(4), 0, 9, 0, true, false);
        private final CommareaBinding binding;

        Request(CicsTask task) {
            this.task = task;
            binding = CommareaBinding.of(task, area, CS)
                    .typed(Lgapdb01Dfhcommarea.class, COMMAREA_LENGTH,
                            Lgapdb01Service::write, Lgapdb01Service::read)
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
        public void answer(ReturnCode answer) {
            Cobol.move(answer.code(), digits(6, 2), CS);
        }

        @Override
        public Policy policy() {
            return new Policy(text(chars(28, 10)), text(chars(38, 10)), integer(74, 10), text(chars(84, 10)),
                    integer(94, 6));
        }

        @Override
        public Endowment endowment(int extra) {
            String padding = extra > 0 ? text(chars(152, Math.min(extra, PADDING_LIMIT))) : null;
            return new Endowment(text(chars(100, 1)), text(chars(101, 1)), text(chars(102, 1)), text(chars(103, 10)),
                    smallint(113, 2), integer(115, 6), text(chars(121, 31)), padding);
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

        @Override
        public Commercial commercial() {
            return new Commercial(text(chars(48, 26)), text(chars(28, 10)), text(chars(38, 10)),
                    text(chars(100, 255)), text(chars(355, 8)), text(chars(363, 11)), text(chars(374, 11)),
                    text(chars(385, 255)), text(chars(640, 255)), cover(895), cover(907), cover(919), cover(931),
                    smallint(943, 4), text(chars(947, 255)));
        }

        private Cover cover(int offset) {
            return new Cover(smallint(offset, 4), integer(offset + 4, 8));
        }

        // ---- Db2 -------------------------------------------------------------------------------------------

        private int sqlcode() {
            return Cobol.num(Field.binary(sqlca.storage(), 12, 9, 0, true, true), CS).intValue();
        }

        /** The new row's key, as DB2-POLICYNUM-INT holds it. */
        private Map<String, Object> newPolicy() {
            Map<String, Object> p = new HashMap<>();
            p.put("db2PolicynumInt", BigDecimal.valueOf(num(policyNum)));
            return p;
        }

        private int insert(String statement, IntSupplier rows) {
            DetSql.update(sqlca, statement, rows, false, CS);
            return sqlcode();
        }

        @Override
        public int insert(RequestType type, Policy policy) {
            Map<String, Object> p = new HashMap<>();
            p.put("db2CustomernumInt", BigDecimal.valueOf(integer(8, 10)));
            p.put("caIssueDate", policy.issueDate());
            p.put("caExpiryDate", policy.expiryDate());
            p.put("db2Policytype", type.policyType());
            p.put("db2BrokeridInt", BigDecimal.valueOf(policy.brokerId()));
            p.put("caBrokersref", policy.brokersRef());
            p.put("db2PaymentInt", BigDecimal.valueOf(policy.payment()));
            return insert("LGAPDB01:268", () -> policies.insertL268Lgapdb01(p));
        }

        @Override
        public void assignPolicyNumber() {
            Map<String, Object> found = DetSql.selectOne(sqlca, "LGAPDB01:308",
                    () -> values.setL308Lgapdb01(new HashMap<>()), CS);
            if (found != null) {
                DetSql.into(sqlca, found, "N", new Field[] {policyNum}, new Field[] {null}, null, CS);
            }
            Cobol.move(policyNum, digits(18, 10), CS);
        }

        @Override
        public void readLastChanged() {
            Map<String, Object> key = newPolicy();
            Map<String, Object> found = DetSql.selectOne(sqlca, "LGAPDB01:316",
                    () -> policies.selectL316Lgapdb01(key), CS);
            if (found != null) {
                DetSql.into(sqlca, found, "X", new Field[] {chars(48, 26)}, new Field[] {null}, null, CS);
            }
        }

        @Override
        public int insert(Endowment endowment) {
            Map<String, Object> p = newPolicy();
            p.put("caEWithProfits", endowment.withProfits());
            p.put("caEEquities", endowment.equities());
            p.put("caEManagedFund", endowment.managedFund());
            p.put("caEFundName", endowment.fundName());
            p.put("db2ETermSint", BigDecimal.valueOf(endowment.term()));
            p.put("db2ESumassuredInt", BigDecimal.valueOf(endowment.sumAssured()));
            p.put("caELifeAssured", endowment.lifeAssured());
            if (endowment.padding() == null) {
                return insert("LGAPDB01:368", () -> endowments.insertL368Lgapdb01(p));
            }
            p.put("wsVaryField", endowment.padding());
            return insert("LGAPDB01:346", () -> endowments.insertL346Lgapdb01(p));
        }

        @Override
        public int insert(House house) {
            Map<String, Object> p = newPolicy();
            p.put("caHPropertyType", house.propertyType());
            p.put("db2HBedroomsSint", BigDecimal.valueOf(house.bedrooms()));
            p.put("db2HValueInt", BigDecimal.valueOf(house.value()));
            p.put("caHHouseName", house.houseName());
            p.put("caHHouseNumber", house.houseNumber());
            p.put("caHPostcode", house.postcode());
            return insert("LGAPDB01:409", () -> houses.insertL409Lgapdb01(p));
        }

        @Override
        public int insert(Motor motor) {
            Map<String, Object> p = newPolicy();
            p.put("caMMake", motor.make());
            p.put("caMModel", motor.model());
            p.put("db2MValueInt", BigDecimal.valueOf(motor.value()));
            p.put("caMRegnumber", motor.regNumber());
            p.put("caMColour", motor.colour());
            p.put("db2MCcSint", BigDecimal.valueOf(motor.cc()));
            p.put("caMManufactured", motor.manufactured());
            p.put("db2MPremiumInt", BigDecimal.valueOf(motor.premium()));
            p.put("db2MAccidentsInt", BigDecimal.valueOf(motor.accidents()));
            return insert("LGAPDB01:449", () -> motors.insertL449Lgapdb01(p));
        }

        @Override
        public int insert(Commercial commercial) {
            Map<String, Object> p = newPolicy();
            p.put("caLastchanged", commercial.requestDate());
            p.put("caIssueDate", commercial.startDate());
            p.put("caExpiryDate", commercial.renewalDate());
            p.put("caBAddress", commercial.address());
            p.put("caBPostcode", commercial.postcode());
            p.put("caBLatitude", commercial.latitude());
            p.put("caBLongitude", commercial.longitude());
            p.put("caBCustomer", commercial.customer());
            p.put("caBProptype", commercial.propertyType());
            put(p, "Fire", commercial.fire());
            put(p, "Crime", commercial.crime());
            put(p, "Flood", commercial.flood());
            put(p, "Weather", commercial.weather());
            p.put("db2BStatusInt", BigDecimal.valueOf(commercial.status()));
            p.put("caBRejectreason", commercial.rejectionReason());
            return insert("LGAPDB01:499", () -> commercials.insertL499Lgapdb01(p));
        }

        private void put(Map<String, Object> p, String risk, Cover cover) {
            p.put("db2B" + risk + "perilInt", BigDecimal.valueOf(cover.peril()));
            p.put("db2B" + risk + "premiumInt", BigDecimal.valueOf(cover.premium()));
        }

        // ---- LGAPVS01 --------------------------------------------------------------------------------------

        @Override
        public void link() {
            Field commarea = Field.group(area, 0, COMMAREA_LENGTH);
            Storage linked = Cobol.commarea(commarea, COMMAREA_LENGTH);
            Lgapvs01Dfhcommarea dto = new Lgapvs01Dfhcommarea();
            Lgapdb01Service.copy(linked, dto);
            String resp = task.link("LGAPVS01", dto, COMMAREA_LENGTH, linked.bytes);
            if ("NORMAL".equals(resp)) {
                if (!task.linkAreaBack()) {
                    Lgapdb01Service.copy(dto, linked);
                }
                Cobol.commareaBack(linked, commarea);
            }
            checkLink(resp);
        }

        // ---- incidents -------------------------------------------------------------------------------------

        @Override
        public void statementFailed(String customer, String policy, String statement, int sqlcode) {
            report((date, time) -> LgapErrorMsg.statement(date, time, customer, policy, statement, sqlcode));
        }

        @Override
        public void noCommarea() {
            report((date, time) -> LgapErrorMsg.database(date, time, " NO COMMAREA RECEIVED", 0));  // no SQLCODE yet
        }

        private void report(BiFunction<String, String, LgapErrorMsg> messageAt) {
            long now = task.asktime() % ABSTIME_DIGITS;  // the 1900 date the source formats is kept
            LgapErrorMsg message = messageAt.apply(CicsTask.formatDate(now, "MMDDYYYY", ""),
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

    private static void write(Lgapdb01Dfhcommarea dto, Storage area) {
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

    private static void read(Lgapdb01Dfhcommarea dto, Storage area) {
        dto.setCaRequestId(Cobol.text(Field.alphanumeric(area, 0, 6, false), CS));
        dto.setCaReturnCode(Cobol.num(Field.zoned(area, 6, 2, 0, false, false, false), CS).intValue());
        dto.setCaCustomerNum(Cobol.num(Field.zoned(area, 8, 10, 0, false, false, false), CS).longValue());
        dto.setCaRequestSpecific(Cobol.text(Field.alphanumeric(area, 18, COMMAREA_LENGTH - 18, false), CS));
    }

    private static void copy(Lgapvs01Dfhcommarea dto, Storage area) {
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

    private static void copy(Storage area, Lgapvs01Dfhcommarea dto) {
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

    public Lgapdb01Dfhcommarea handleLink(Lgapdb01Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request);
        region.run(task, PROGRAM, this::runTask);
        return request;
    }

    public Lgapdb01Dfhcommarea handleLink(Lgapdb01Dfhcommarea request, byte[] area) {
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
