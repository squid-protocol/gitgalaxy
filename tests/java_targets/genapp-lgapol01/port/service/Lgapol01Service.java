package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.dto.contract.Lgapdb01Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgapol01Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.LgstsqDfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.errorlog.CaErrorMsg;
import com.gitgalaxy.modernized.errorlog.LgapErrorMsg;
import com.gitgalaxy.modernized.policy.PolicyAdd.ReturnCode;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.Map;
import org.springframework.stereotype.Service;

/**
 * LGAPOL01, the add-policy service: check that the COMMAREA holds its header, and hand it to LGAPDB01, which knows the
 * kinds of policy.
 */
@Service
public class Lgapol01Service {

    static final String PROGRAM = "LGAPOL01";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final int COMMAREA_LENGTH = 32500;
    private static final int HEADER_LENGTH = 28;
    private static final long ABSTIME_DIGITS = 100_000_000L;  // WS-ABSTIME PIC S9(8) COMP keeps eight digits

    private byte[] lastLinkBytes;

    /** The rules: what the request needs before the database service may have it. */
    static final class PolicyAddRequest {

        interface Request {
            void answer(ReturnCode code);
        }

        interface Lgapdb01Program {
            void link();
        }

        interface Incidents {
            void noCommarea();

            RuntimeException abend(String code);
        }

        interface Ports extends Lgapdb01Program, Incidents {
        }

        static void run(int calen, Request request, Ports ports) {
            if (calen == 0) {
                ports.noCommarea();
                throw ports.abend("LGCA");
            }
            request.answer(ReturnCode.OK);
            if (calen < HEADER_LENGTH) {
                request.answer(ReturnCode.TOO_SHORT);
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
                request.binding.run(() -> PolicyAddRequest.run(request.eibcalen(), request, request));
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

    private final class Request implements PolicyAddRequest.Request, PolicyAddRequest.Ports {

        private final CicsTask task;
        private final Storage area = blankCommarea();
        private final Field returnCode = Field.zoned(area, 6, 2, 0, false, false, false);
        private final CommareaBinding binding;

        Request(CicsTask task) {
            this.task = task;
            binding = CommareaBinding.of(task, area, CS)
                    .typed(Lgapol01Dfhcommarea.class, COMMAREA_LENGTH,
                            Lgapol01Service::write, Lgapol01Service::read)
                    .bind();
        }

        /** EIBCALEN as the program reads it: an S9(4) halfword that keeps four digits (32500 reads as 2500). */
        int eibcalen() {
            return binding.calen() % 10_000;
        }

        @Override
        public void answer(ReturnCode answer) {
            Cobol.move(answer.code(), returnCode, CS);
        }

        @Override
        public void link() {
            Field commarea = Field.group(area, 0, COMMAREA_LENGTH);
            Storage linked = Cobol.commarea(commarea, COMMAREA_LENGTH);
            Lgapdb01Dfhcommarea dto = new Lgapdb01Dfhcommarea();
            Lgapol01Service.copy(linked, dto);
            String resp = task.link("LGAPDB01", dto, COMMAREA_LENGTH, linked.bytes);
            if ("NORMAL".equals(resp)) {
                if (!task.linkAreaBack()) {
                    Lgapol01Service.copy(dto, linked);
                }
                Cobol.commareaBack(linked, commarea);
            }
            checkLink(resp);
        }

        @Override
        public void noCommarea() {
            long now = task.asktime() % ABSTIME_DIGITS;  // the 1900 date the source formats is kept
            LgapErrorMsg message = LgapErrorMsg.request(CicsTask.formatDate(now, "MMDDYYYY", ""),
                    CicsTask.formatTime(now, ""), " NO COMMAREA RECEIVED");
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

    private static void write(Lgapol01Dfhcommarea dto, Storage area) {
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

    private static void read(Lgapol01Dfhcommarea dto, Storage area) {
        dto.setCaRequestId(Cobol.text(Field.alphanumeric(area, 0, 6, false), CS));
        dto.setCaReturnCode(Cobol.num(Field.zoned(area, 6, 2, 0, false, false, false), CS).intValue());
        dto.setCaCustomerNum(Cobol.num(Field.zoned(area, 8, 10, 0, false, false, false), CS).longValue());
        dto.setCaRequestSpecific(Cobol.text(Field.alphanumeric(area, 18, COMMAREA_LENGTH - 18, false), CS));
    }

    private static void copy(Lgapdb01Dfhcommarea dto, Storage area) {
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

    private static void copy(Storage area, Lgapdb01Dfhcommarea dto) {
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

    public Lgapol01Dfhcommarea handleLink(Lgapol01Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request);
        region.run(task, PROGRAM, this::runTask);
        return request;
    }

    public Lgapol01Dfhcommarea handleLink(Lgapol01Dfhcommarea request, byte[] area) {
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
