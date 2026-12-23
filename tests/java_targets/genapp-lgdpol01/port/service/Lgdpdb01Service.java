package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.cobolrt.sql.DetSql;
import com.gitgalaxy.modernized.dto.contract.Lgdpdb01Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgdpvs01Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.LgstsqDfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.errorlog.CaErrorMsg;
import com.gitgalaxy.modernized.errorlog.Lgdpdb01ErrorMsg;
import com.gitgalaxy.modernized.repository.db2.PolicyRepository;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.springframework.stereotype.Service;

/**
 * GenApp's delete-policy service (CICS program LGDPDB01), LINKed with the LGCMAREA COMMAREA. The rules are
 * PolicyDelete's; this class is its CICS entry and its adapters: the Db2 POLICY table, the LINK to the file delete
 * (LGDPVS01) and the incident report.
 */
@Service
public class Lgdpdb01Service {

    static final String PROGRAM = "LGDPDB01";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final int COMMAREA_LENGTH = 32500;
    private static final long ABSTIME_DIGITS = 100_000_000L;  // WS-ABSTIME PIC S9(8) COMP keeps eight digits
    /** The DELETE's place in the program (a planned SQL fault is planned there). */
    static final String DELETE_STATEMENT = "LGDPDB01:189";

    private final PolicyRepository policies;
    private byte[] lastLinkBytes;

    public Lgdpdb01Service(PolicyRepository policies) {
        this.policies = policies;
    }

    /** Delete a policy: from the POLICY table, then (by LGDPVS01) from the policy file. */
    static final class PolicyDelete {

        private static final List<String> DELETES = List.of("01DEND", "01DHOU", "01DCOM", "01DMOT");

        interface Request {
            String requestId();

            void answer(String returnCode);
        }

        interface PolicyTable {
            /** Delete the request's policy of the request's customer: the SQLCODE. */
            int delete();
        }

        interface Lgdpvs01Program {
            void link();
        }

        interface Incidents {
            /** The delete failed with that SQLCODE. */
            void deleteFailed(int sqlcode);

            void noCommarea();

            RuntimeException abend(String code);
        }

        interface Ports extends PolicyTable, Lgdpvs01Program, Incidents {
        }

        static void run(int calen, Request request, Ports ports) {
            if (calen == 0) {
                ports.noCommarea();
                throw ports.abend("LGCA");
            }
            request.answer("00");
            if (calen < 28) {
                request.answer("98");
                return;
            }
            if (!DELETES.contains(request.requestId())) {
                request.answer("99");
                return;
            }
            int sqlcode = ports.delete();
            if (sqlcode != 0) {  // +100, no such policy, is a failure too
                request.answer("90");
                ports.deleteFailed(sqlcode);
                return;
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
                request.binding.run(() -> PolicyDelete.run(request.binding.calen(), request, request));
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

    /** DB2-CUSTOMERNUM-INT and DB2-POLICYNUM-INT are S9(9) COMP: a ten-digit number's last nine digits. */
    private static Field hostInteger(Field number) {
        Field host = Field.binary(new Storage(4), 0, 9, 0, true, false);
        Cobol.move(number, host, CS);
        return host;
    }

    private final class Request implements PolicyDelete.Request, PolicyDelete.Ports {

        private final CicsTask task;
        private final Storage area = blankCommarea();
        private final Field requestId = Field.alphanumeric(area, 0, 6, false);
        private final Field returnCode = Field.zoned(area, 6, 2, 0, false, false, false);
        private final Field customerNumber = Field.zoned(area, 8, 10, 0, false, false, false);
        private final Field policyNumber = Field.zoned(area, 18, 10, 0, false, false, false);
        private final CommareaBinding binding;

        Request(CicsTask task) {
            this.task = task;
            binding = CommareaBinding.of(task, area, CS)
                    .typed(Lgdpdb01Dfhcommarea.class, COMMAREA_LENGTH,
                            Lgdpdb01Service::write, Lgdpdb01Service::read)
                    .bind();
        }

        @Override
        public String requestId() {
            return Cobol.text(requestId, CS);
        }

        @Override
        public void answer(String code) {
            Cobol.move(code, returnCode, CS);
        }

        @Override
        public int delete() {
            Storage sqlca = sqlca();
            Map<String, Object> p = new HashMap<>();
            p.put("db2CustomernumInt", DetSql.numIn(hostInteger(customerNumber), CS));
            p.put("db2PolicynumInt", DetSql.numIn(hostInteger(policyNumber), CS));
            DetSql.update(Field.group(sqlca, 0, 136), DELETE_STATEMENT, () -> policies.deleteL189Lgdpdb01(p), true,
                    CS);
            return Cobol.num(Field.binary(sqlca, 12, 9, 0, true, true), CS).intValue();
        }

        @Override
        public void link() {
            Field commarea = Field.group(area, 0, COMMAREA_LENGTH);
            Storage linked = Cobol.commarea(commarea, COMMAREA_LENGTH);
            Lgdpvs01Dfhcommarea dto = new Lgdpvs01Dfhcommarea();
            Lgdpdb01Service.copy(linked, dto);
            String resp = task.link("LGDPVS01", dto, COMMAREA_LENGTH, linked.bytes);
            if ("NORMAL".equals(resp)) {
                if (!task.linkAreaBack()) {
                    Lgdpdb01Service.copy(dto, linked);
                }
                Cobol.commareaBack(linked, commarea);
            }
            checkLink(resp);
        }

        @Override
        public void deleteFailed(int sqlcode) {
            report(Lgdpdb01ErrorMsg.statement(Cobol.text(customerNumber, CS), Cobol.text(policyNumber, CS),
                    " DELETE POLICY  "), sqlcode);
        }

        @Override
        public void noCommarea() {
            report(" NO COMMAREA RECEIVED", 0);  // the SQLCODE is still zero
        }

        private void report(String what, int sqlcode) {
            long now = task.asktime() % ABSTIME_DIGITS;  // the 1900 date the source formats is kept
            var message = new Lgdpdb01ErrorMsg(CicsTask.formatDate(now, "MMDDYYYY", ""),
                    CicsTask.formatTime(now, ""), what, sqlcode);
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

    private static void write(Lgdpdb01Dfhcommarea dto, Storage area) {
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

    private static void read(Lgdpdb01Dfhcommarea dto, Storage area) {
        dto.setCaRequestId(Cobol.text(Field.alphanumeric(area, 0, 6, false), CS));
        dto.setCaReturnCode(Cobol.num(Field.zoned(area, 6, 2, 0, false, false, false), CS).intValue());
        dto.setCaCustomerNum(Cobol.num(Field.zoned(area, 8, 10, 0, false, false, false), CS).longValue());
        dto.setCaRequestSpecific(Cobol.text(Field.alphanumeric(area, 18, COMMAREA_LENGTH - 18, false), CS));
    }

    private static void copy(Lgdpvs01Dfhcommarea dto, Storage area) {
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

    private static void copy(Storage area, Lgdpvs01Dfhcommarea dto) {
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

    public Lgdpdb01Dfhcommarea handleLink(Lgdpdb01Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request);
        region.run(task, PROGRAM, this::runTask);
        return request;
    }

    public Lgdpdb01Dfhcommarea handleLink(Lgdpdb01Dfhcommarea request, byte[] area) {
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
