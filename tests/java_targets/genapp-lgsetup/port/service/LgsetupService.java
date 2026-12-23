package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.dto.contract.LgsetupDfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.statistics.StatisticsCounter;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import org.springframework.stereotype.Service;

/**
 * GenApp's set-up transaction (CICS program LGSETUP): empties the application's queues, writes the control queue
 * GENACNTL afresh, starts the customer numbers at the highest one typed after the transaction id and sets every
 * statistics counter (statistics.StatisticsCounter) to zero.
 */
@Service
public class LgsetupService {

    static final String PROGRAM = "LGSETUP";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final Charset REGION = DetCics.region("IBM037");

    private byte[] lastAnswerBytes;

    /** The rule of the program, over its ports. */
    static final class ApplicationReset {

        static final String CONTROL_QUEUE = "GENACNTL";
        /** Errors, start time, statistics and control: the order they are deleted in. */
        static final List<String> QUEUES = List.of("GENAERRS", "GENASTRT", "GENASTAT", CONTROL_QUEUE);
        static final String CUSTOMER_NUMBER_COUNTER = "GENACUSTNUM";
        /** The highest customer number when the terminal names none. */
        static final long DEFAULT_HIGHEST = 11;
        static final String EYECATCHER = "**** GENAPP CNTL";
        static final String LOW_ITEM = "LOW CUSTOMER=";
        static final String HIGH_ITEM = "HIGH CUSTOMER=";

        interface Terminal {
            /** The number typed after the transaction id; `otherwise` when nothing follows it. */
            long numberTyped(long otherwise);

            void send(String text);
        }

        interface Queues {
            void delete(String queue);

            /** Writes the item over `length` bytes: spaces follow what is shorter. */
            void write(String queue, String item, int length);
        }

        /** The counters of the pool GENA. */
        interface Counters {
            /** Takes the counter away, so that it can be defined again. */
            void drop(String counter);

            void define(String counter, long value);
        }

        static void run(Terminal terminal, Queues queues, Counters counters) {
            long highest = terminal.numberTyped(DEFAULT_HIGHEST);
            QUEUES.forEach(queues::delete);
            queues.write(CONTROL_QUEUE, EYECATCHER, 20);
            queues.write(CONTROL_QUEUE, LOW_ITEM, 23);  // the numbers are not written: see README
            queues.write(CONTROL_QUEUE, HIGH_ITEM, 24);
            redefine(counters, CUSTOMER_NUMBER_COUNTER, highest);
            StatisticsCounter.all().forEach(c -> redefine(counters, c.counterName(), 0));
            terminal.send(HIGH_ITEM + String.format("%010d", highest));
        }

        private static void redefine(Counters counters, String name, long value) {
            counters.drop(name);
            counters.define(name, value);
        }
    }

    /** One task of the program. */
    public void runTask(CicsTask task) {
        boolean truncBinary = Cobol.swapTruncBinary(true);  // TRUNC(STD), NUMPROC(NOPFD)
        boolean numprocPfd = Cobol.swapNumprocPfd(false);
        try {
            Request request = new Request(task);
            try {
                request.binding.run(() -> ApplicationReset.run(request, request, request));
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

    /** One task's terminal and EXEC CICS commands: the byte boundary of the rule. */
    private static final class Request
            implements ApplicationReset.Terminal, ApplicationReset.Queues, ApplicationReset.Counters {
        private final CicsTask task;
        private final CommareaBinding binding;

        Request(CicsTask task) {
            this.task = task;
            this.binding = CommareaBinding.of(task, blankCommarea(), CS)
                    .typed(LgsetupDfhcommarea.class, 84, LgsetupService::write, LgsetupService::read)
                    .bind();
        }

        /**
         * RECEIVE into the transaction id, a space and 74 bytes, LENGTH 80. What follows the first five bytes is
         * moved to a PIC S9(8) binary item.
         */
        @Override
        public long numberTyped(long otherwise) {
            Storage line = blank(79);
            CicsTask.Received received = task.receive(80, false);
            DetCics.received(Field.group(line, 0, 79), received.data(), CS);
            int length = received.length();
            if (length <= 5) {
                return otherwise;
            }
            Field number = Field.binary(new Storage(4), 0, 8, 0, true, false);
            Cobol.move(Field.alphanumeric(line, 5, 74, false).ref(1, length - 5), number, CS);
            return Cobol.num(number, CS).longValue();
        }

        /** SEND TEXT LENGTH(24) WAIT ERASE FREEKB. */
        @Override
        public void send(String text) {
            int[] planned = task.planned("SEND-TEXT", "-");
            if (planned[0] == 0) {
                task.sendText(text, 24, "ERASE", "FREEKB", "WAIT");
            } else {
                // No HANDLE: CICS's default action for the condition.
                DetCics.resolveCondition(Map.of(), task, DetCics.condition(planned[0]), Map.of(), this::ended);
            }
        }

        /** DELETEQ TS; its response is not tested. */
        @Override
        public void delete(String name) {
            task.deleteqTs(name);
        }

        /** WRITEQ TS NOSUSPEND; its response is not tested. */
        @Override
        public void write(String queue, String item, int length) {
            byte[] from = item.getBytes(CS);
            Field field = Field.alphanumeric(Storage.of(from), 0, from.length, false);
            task.writeqTs(queue, DetCics.toRegion(DetCics.padded(field, length, "WRITEQ TS", CS), CS, REGION));
        }

        /** DELETE COUNTER; its response is not tested. */
        @Override
        public void drop(String counter) {
            task.deleteCounter(StatisticsCounter.POOL, counter);
        }

        /** DEFINE COUNTER, from 0 to the largest fullword; its response is not tested. */
        @Override
        public void define(String counter, long value) {
            task.defineCounter(StatisticsCounter.POOL, counter, (int) value, 0, Integer.MAX_VALUE);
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
        Storage area = blank(84);
        Arrays.fill(area.bytes, 14, 24, "0".getBytes(CS)[0]);
        return area;
    }

    private static void write(LgsetupDfhcommarea dto, Storage area) {
        if (dto == null) {
            return;
        }
        Cobol.move(dto.getCommaDataH() == null ? "" : dto.getCommaDataH(),
                Field.alphanumeric(area, 0, 14, false), CS);
        Cobol.move(dto.getCommaDataHigh() == null ? BigDecimal.ZERO
                : new BigDecimal(dto.getCommaDataHigh().toString()),
                Field.zoned(area, 14, 10, 0, false, false, false), CS);
    }

    private static void read(LgsetupDfhcommarea dto, Storage area) {
        dto.setCommaDataH(Cobol.text(Field.alphanumeric(area, 0, 14, false), CS));
        dto.setCommaDataHigh(Cobol.num(Field.zoned(area, 14, 10, 0, false, false, false), CS).longValue());
    }

    /** The task ended (an abend): unwinds the program. */
    private static final class TaskEnded extends RuntimeException {
        private static final long serialVersionUID = 1L;
    }

    public LgsetupDfhcommarea handleTransaction(String transid, LgsetupDfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.transaction(transid, request);
        region.run(task, PROGRAM, this::runTask);
        return task.returned(LgsetupDfhcommarea.class);
    }

    public LgsetupDfhcommarea handleTransaction(String transid, LgsetupDfhcommarea request, byte[] area) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.transaction(transid, request, area);
        region.run(task, PROGRAM, this::runTask);
        lastAnswerBytes = task.returnedBytes();
        return task.returned(LgsetupDfhcommarea.class);
    }

    /** The bytes the last byte-carrying handleTransaction's RETURN passed on (a copy; null: none). */
    public byte[] lastAnswerBytes() {
        return DetCics.copyBytes(lastAnswerBytes);
    }
}
