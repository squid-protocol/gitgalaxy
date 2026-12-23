package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.cobolrt.sql.DetSql;
import com.gitgalaxy.modernized.dto.contract.Lgacdb02Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.LgstsqDfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.errorlog.CaErrorMsg;
import com.gitgalaxy.modernized.errorlog.LgacErrorMsg;
import com.gitgalaxy.modernized.repository.db2.CustomerSecureRepository;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;
import java.util.function.BiFunction;
import org.springframework.stereotype.Service;

/**
 * GenApp's add-customer-password service (CICS program LGACDB02), LINKed by LGACDB01 with its own COMMAREA. The rules
 * are PasswordRegistration's; this class is its CICS entry and its adapters: the Db2 CUSTOMER_SECURE table and the
 * incident report.
 */
@Service
public class Lgacdb02Service {

    static final String PROGRAM = "LGACDB02";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final int COMMAREA_LENGTH = 32500;
    private static final long ABSTIME_DIGITS = 100_000_000L;  // WS-ABSTIME PIC S9(8) COMP keeps eight digits
    /** The INSERT's place in the program (a planned SQL fault is planned there). */
    static final String INSERT_STATEMENT = "LGACDB02:166";

    private final CustomerSecureRepository security;
    private byte[] lastLinkBytes;

    public Lgacdb02Service(CustomerSecureRepository security) {
        this.security = security;
    }

    /** Add a new customer's security row: the request's password, under the request's customer number. */
    static final class PasswordRegistration {

        /** What D2-RETURN-CODE tells the caller. */
        enum Answer {
            ADDED("00"), FAILED("98"), UNKNOWN_REQUEST("99");

            final String code;

            Answer(String code) {
                this.code = code;
            }
        }

        static final String ADD_CUSTOMER = "02ACUS";

        interface Request {
            String requestId();

            void answer(Answer answer);
        }

        interface SecurityTable {
            /** INSERT the request's row; the SQLCODE. */
            int insert();
        }

        interface Incidents {
            void insertFailed(int sqlcode);

            void noCommarea();

            RuntimeException abend(String code);
        }

        interface Ports extends SecurityTable, Incidents {
        }

        static void run(int calen, Request request, Ports ports) {
            if (calen == 0) {
                ports.noCommarea();
                throw ports.abend("LGCA");
            }
            request.answer(Answer.ADDED);  // until the INSERT says otherwise
            // the source checks no length: a short COMMAREA reaches the INSERT
            if (!ADD_CUSTOMER.equals(request.requestId())) {
                request.answer(Answer.UNKNOWN_REQUEST);
                return;
            }
            int sqlcode = ports.insert();
            if (sqlcode != 0) {
                request.answer(Answer.FAILED);
                ports.insertFailed(sqlcode);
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
                request.binding.run(() -> PasswordRegistration.run(request.binding.calen(), request, request));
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

    /** A PIC S9(9) COMP host variable holding what an item holds. */
    private static Field integer(Field from) {
        Field to = Field.binary(new Storage(4), 0, 9, 0, true, false);
        Cobol.move(from, to, CS);
        return to;
    }

    private final class Request implements PasswordRegistration.Request, PasswordRegistration.Ports {

        private final CicsTask task;
        private final Storage area = blankCommarea();
        private final Field returnCode = Field.zoned(area, 6, 2, 0, false, false, false);
        private final Field customerNumber = Field.zoned(area, 8, 10, 0, false, false, false);
        private final CommareaBinding binding;

        Request(CicsTask task) {
            this.task = task;
            binding = CommareaBinding.of(task, area, CS)
                    .typed(Lgacdb02Dfhcommarea.class, COMMAREA_LENGTH,
                            Lgacdb02Service::write, Lgacdb02Service::read)
                    .bind();
        }

        @Override
        public void answer(PasswordRegistration.Answer answer) {
            Cobol.move(answer.code, returnCode, CS);
        }

        @Override
        public String requestId() {
            return Cobol.text(Field.alphanumeric(area, 0, 6, false), CS);
        }

        @Override
        public int insert() {
            Map<String, Object> p = new HashMap<>();
            p.put("db2CustomernumInt", DetSql.numIn(integer(customerNumber), CS));
            p.put("d2CustsecrPass", DetSql.charIn(Field.alphanumeric(area, 18, 32, false), CS));
            p.put("d2CustsecrState", DetSql.charIn(Field.alphanumeric(area, 54, 1, false), CS));
            p.put("db2CustomercntInt",
                    DetSql.numIn(integer(Field.alphanumeric(area, 50, 4, false)), CS));
            Storage sqlca = sqlca();
            DetSql.update(Field.group(sqlca, 0, 136), INSERT_STATEMENT,
                    () -> security.insertL166Lgacdb02(p), false, CS);
            return Cobol.num(Field.binary(sqlca, 12, 9, 0, true, true), CS).intValue();
        }

        @Override
        public void insertFailed(int sqlcode) {
            report((date, time) -> LgacErrorMsg.database(date, time, PROGRAM,
                    LgacErrorMsg.statement(" INSERT SECURITY"), sqlcode));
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

    private static void write(Lgacdb02Dfhcommarea dto, Storage area) {
        if (dto == null) {
            return;
        }
        Cobol.move(text(dto.getD2RequestId()), Field.alphanumeric(area, 0, 6, false), CS);
        Cobol.move(number(dto.getD2ReturnCode()), Field.zoned(area, 6, 2, 0, false, false, false), CS);
        Cobol.move(number(dto.getD2CustomerNum()), Field.zoned(area, 8, 10, 0, false, false, false), CS);
        Cobol.move(text(dto.getD2CustsecrPass()), Field.alphanumeric(area, 18, 32, false), CS);
        Cobol.move(text(dto.getD2CustsecrCount()), Field.alphanumeric(area, 50, 4, false), CS);
        Cobol.move(text(dto.getD2CustsecrState()), Field.alphanumeric(area, 54, 1, false), CS);
        Cobol.move(text(dto.getD2CustsecrData()), Field.alphanumeric(area, 55, COMMAREA_LENGTH - 55, false), CS);
    }

    private static void read(Lgacdb02Dfhcommarea dto, Storage area) {
        dto.setD2RequestId(Cobol.text(Field.alphanumeric(area, 0, 6, false), CS));
        dto.setD2ReturnCode(Cobol.num(Field.zoned(area, 6, 2, 0, false, false, false), CS).intValue());
        dto.setD2CustomerNum(Cobol.num(Field.zoned(area, 8, 10, 0, false, false, false), CS).longValue());
        dto.setD2CustsecrPass(Cobol.text(Field.alphanumeric(area, 18, 32, false), CS));
        dto.setD2CustsecrCount(Cobol.text(Field.alphanumeric(area, 50, 4, false), CS));
        dto.setD2CustsecrState(Cobol.text(Field.alphanumeric(area, 54, 1, false), CS));
        dto.setD2CustsecrData(Cobol.text(Field.alphanumeric(area, 55, COMMAREA_LENGTH - 55, false), CS));
    }

    private static String text(String value) {
        return value == null ? "" : value;
    }

    private static BigDecimal number(Number value) {
        return value == null ? BigDecimal.ZERO : new BigDecimal(value.toString());
    }

    /** The task ended (an abend): unwinds the program. */
    private static final class TaskEnded extends RuntimeException {
        private static final long serialVersionUID = 1L;
    }

    public Lgacdb02Dfhcommarea handleLink(Lgacdb02Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request);
        region.run(task, PROGRAM, this::runTask);
        return request;
    }

    public Lgacdb02Dfhcommarea handleLink(Lgacdb02Dfhcommarea request, byte[] area) {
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
