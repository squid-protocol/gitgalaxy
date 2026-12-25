package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.dto.contract.Lgwebst5Dfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.statistics.StatisticsCounter;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.EnumMap;
import java.util.List;
import java.util.Map;
import org.springframework.stereotype.Service;

/**
 * GenApp's statistics collector (CICS program LGWEBST5, transaction SSST), which restarts itself every minute: it
 * reads the customer number counter and the request counters (statistics.StatisticsCounter) and, for each figure,
 * keeps a queue of three items for the business monitor: the value now, the value before and the difference.
 */
@Service
public class Lgwebst5Service {

    static final String PROGRAM = "LGWEBST5";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final Charset REGION = DetCics.region("IBM037");

    private byte[] lastAnswerBytes;

    /** The rule of the program, over its ports. */
    static final class Collection {

        static final String TRANSACTION = "SSST";
        static final int INTERVAL_MINUTES = 1;
        /** The time of the last run, and then the seconds since the one before it. */
        static final String INTERVAL_QUEUE = "GENA000V";
        /** The last run's time when the queue gives none. */
        static final String NOON = "120000";
        static final String CUSTOMER_NUMBER_COUNTER = "GENACUSTNUM";
        static final String CUSTOMER_NUMBER_QUEUE = "GENAX05V";
        static final String SUCCESSES_QUEUE = "GENAX00V";
        static final String OTHER_COUNTER = "GENAOTHER";

        /** What a request does, and the queue that totals the successful ones of that kind. */
        enum Kind {
            INQUIRY("GENAX01V"), ADD("GENAX02V"), UPDATE("GENAX03V"), DELETE("GENAX04V");

            final String totalQueue;

            Kind(String totalQueue) {
                this.totalQueue = totalQueue;
            }
        }

        /** A request with counters, and the queue of its successes. */
        record Counted(String request, Kind kind, String queue) {
        }

        static final List<Counted> REQUESTS = List.of(
                new Counted("01ICUS", Kind.INQUIRY, "GENA100V"),
                new Counted("01ACUS", Kind.ADD, "GENA200V"),
                new Counted("01IMOT", Kind.INQUIRY, "GENA300V"),
                new Counted("01AMOT", Kind.ADD, "GENA400V"),
                new Counted("01DMOT", Kind.DELETE, "GENA500V"),
                new Counted("01UMOT", Kind.UPDATE, "GENA600V"),
                new Counted("01IEND", Kind.INQUIRY, "GENA700V"),
                new Counted("01AEND", Kind.ADD, "GENA800V"),
                new Counted("01DEND", Kind.DELETE, "GENA900V"),
                new Counted("01UEND", Kind.UPDATE, "GENAA00V"),
                new Counted("01IHOU", Kind.INQUIRY, "GENAB00V"),
                new Counted("01AHOU", Kind.ADD, "GENAC00V"),
                new Counted("01DHOU", Kind.DELETE, "GENAD00V"),
                new Counted("01UHOU", Kind.UPDATE, "GENAE00V"),
                new Counted("01ICOM", Kind.INQUIRY, "GENAF00V"),
                new Counted("01ACOM", Kind.ADD, "GENAG00V"),
                new Counted("01DCOM", Kind.DELETE, "GENAH00V"));

        /** A time of day, as the queue and the clock write it: HHMMSS. */
        record TimeOfDay(long hours, long minutes, long seconds) {
            long inSeconds() {
                return hours * 3600 + minutes * 60 + seconds;
            }
        }

        interface Clock {
            /** Now, as HHMMSS. */
            String time();

            TimeOfDay parts(String hhmmss);
        }

        interface Intervals {
            /** The first item of the queue; `otherwise` when it cannot be read. */
            String lastRun(String queue, String otherwise);

            void delete(String queue);

            void write(String queue, String item);
        }

        /** The queues of a figure. One area is read into and written from, for every queue. */
        interface Figures {
            /** The first item of the queue; when it cannot be read, what the area still holds. */
            long previous(String queue);

            void delete(String queue);

            void append(String queue, long figure);
        }

        /** The counters of the pool GENA. */
        interface Counters {
            /** The counter's value; `otherwise` when it cannot be read. */
            long query(String counter, long otherwise);
        }

        interface Scheduler {
            void startAfterMinutes(String transaction, int minutes);
        }

        interface Region {
            void assignApplid();
        }

        static void run(Clock clock, Intervals intervals, Figures figures, Counters counters, Scheduler scheduler,
                Region region) {
            recordInterval(clock, intervals, scheduler);

            // A counter that cannot be read leaves the value last read, which is then counted again.
            long value = counters.query(CUSTOMER_NUMBER_COUNTER, 0);
            publish(figures, CUSTOMER_NUMBER_QUEUE, value);

            long successes = 0;
            Map<Kind, Long> totals = new EnumMap<>(Kind.class);
            for (Counted counted : REQUESTS) {
                value = counters.query(name(counted, StatisticsCounter.SUCCEEDED), value);
                successes = (successes + value) % 1_000_000_000L;  // nine digits
                totals.merge(counted.kind(), value, (total, more) -> (total + more) % 100_000_000L);  // eight
                publish(figures, counted.queue(), value);
                // The failures are read and not published; the value still carries to the next counter.
                value = counters.query(name(counted, StatisticsCounter.FAILED), value);
            }
            counters.query(OTHER_COUNTER, value);  // read, and used by nothing

            publish(figures, SUCCESSES_QUEUE, successes);
            for (Kind kind : Kind.values()) {
                publish(figures, kind.totalQueue, totals.get(kind));
            }
            region.assignApplid();  // the name goes into a list that is never sent
        }

        /** Restarts the transaction, and records the time of this run and the seconds since the last one. */
        private static void recordInterval(Clock clock, Intervals intervals, Scheduler scheduler) {
            String now = clock.time();
            String last = intervals.lastRun(INTERVAL_QUEUE, NOON);
            intervals.delete(INTERVAL_QUEUE);
            intervals.write(INTERVAL_QUEUE, now);
            long elapsed = clock.parts(now).inSeconds() - clock.parts(last).inSeconds();
            intervals.write(INTERVAL_QUEUE, String.format("%06d", Math.abs(elapsed) % 1_000_000L));
            scheduler.startAfterMinutes(TRANSACTION, INTERVAL_MINUTES);
        }

        /** Replaces the figure's queue: the value now, the value before, the difference (none of them signed). */
        private static void publish(Figures figures, String queue, long value) {
            long now = Math.abs(value) % 1_000_000_000L;
            long before = figures.previous(queue);
            figures.delete(queue);
            figures.append(queue, now);
            figures.append(queue, before);
            figures.append(queue, Math.abs(now - before));
        }

        private static String name(Counted counted, String result) {
            return new StatisticsCounter(counted.request(), result).counterName();
        }
    }

    /** One task of the program. */
    public void runTask(CicsTask task) {
        boolean truncBinary = Cobol.swapTruncBinary(true);  // TRUNC(STD), NUMPROC(NOPFD)
        boolean numprocPfd = Cobol.swapNumprocPfd(false);
        try {
            Request request = new Request(task);
            request.binding.run(() -> Collection.run(request, request, request, request, request, request));
            if (!task.ended()) {
                request.binding.toCaller();
                task.returnTransid(null, null);
            }
        } finally {
            Cobol.swapTruncBinary(truncBinary);
            Cobol.swapNumprocPfd(numprocPfd);
        }
    }

    /** One task's EXEC CICS commands: the byte boundary of the rule. Every response is in RESP: nothing abends. */
    private static final class Request implements Collection.Clock, Collection.Intervals, Collection.Figures,
            Collection.Counters, Collection.Scheduler, Collection.Region {
        private final CicsTask task;
        private final CommareaBinding binding;
        /** The area every rate queue is read into and written from. */
        private final Field area = Field.alphanumeric(blank(9), 0, 9, false);

        Request(CicsTask task) {
            this.task = task;
            this.binding = CommareaBinding.of(task, blankCommarea(), CS)
                    .typed(Lgwebst5Dfhcommarea.class, 84, Lgwebst5Service::write, Lgwebst5Service::read)
                    .bind();
        }

        /** ASKTIME, FORMATTIME TIME. ABSTIME is a PIC S9(8) binary item here: eight digits of it are kept. */
        @Override
        public String time() {
            long abstime = Cobol.binary(BigDecimal.valueOf(task.asktime()), 8, true, false, CS);
            Field time = Field.alphanumeric(blank(8), 0, 8, false);
            Cobol.move(CicsTask.formatTime(abstime, ""), time, CS);
            return Cobol.text(time, CS).substring(0, 6);
        }

        /** Each pair of characters as the number the program computes with. */
        @Override
        public Collection.TimeOfDay parts(String hhmmss) {
            return new Collection.TimeOfDay(number(hhmmss.substring(0, 2), 6), number(hhmmss.substring(2, 4), 6),
                    number(hhmmss.substring(4, 6), 6));
        }

        /** READQ TS ITEM(1) LENGTH(6). */
        @Override
        public String lastRun(String queue, String otherwise) {
            Field into = Field.alphanumeric(blank(6), 0, 6, false);
            return readFirst(queue, into) ? Cobol.text(into, CS) : otherwise;
        }

        @Override
        public long previous(String queue) {
            readFirst(queue, area);
            return number(Cobol.text(area, CS), 9);
        }

        /** DELETEQ TS; its response is not tested. */
        @Override
        public void delete(String queue) {
            task.deleteqTs(queue);
        }

        @Override
        public void write(String queue, String item) {
            Field from = Field.alphanumeric(blank(item.length()), 0, item.length(), false);
            Cobol.move(item, from, CS);
            writeq(queue, from, item.length());
        }

        @Override
        public void append(String queue, long figure) {
            Cobol.move(String.format("%09d", figure), area, CS);
            writeq(queue, area, 9);
        }

        /** QUERY COUNTER; the value is received in a PIC S9(8) binary item. */
        @Override
        public long query(String counter, long otherwise) {
            int[] answer = task.queryCounter(StatisticsCounter.POOL, counter, false);
            if (answer[0] == 0 || answer[0] == 22) {
                return Cobol.binary(BigDecimal.valueOf(answer[2]), 8, true, false, CS);
            }
            return otherwise;
        }

        /** START AFTER MINUTES; its response is not tested. */
        @Override
        public void startAfterMinutes(String transaction, int minutes) {
            task.startRequest(transaction).after(null, minutes, null).issue();
        }

        @Override
        public void assignApplid() {
            task.assignApplid();
        }

        /** Reads into the area, over what it holds; true when the response is NORMAL. */
        private boolean readFirst(String queue, Field into) {
            CicsTask.TsResult read = task.readqTs(queue, 1, into.length());
            if (read.data() != null) {
                DetCics.put(into, DetCics.fromRegion(read.data(), REGION, CS));
            }
            return DetCics.resp(read.resp()) == 0;
        }

        /** WRITEQ TS; its response is not tested. */
        private void writeq(String queue, Field from, int length) {
            task.writeqTs(queue, DetCics.toRegion(DetCics.padded(from, length, "WRITEQ TS", CS), CS, REGION));
        }
    }

    /** Characters moved to an unsigned numeric item of so many digits. */
    private static long number(String text, int digits) {
        Field number = Field.zoned(blank(digits), 0, digits, 0, false, false, false);
        Cobol.move(text, number, CS);
        return Cobol.num(number, CS).longValue();
    }

    private static Storage blank(int length) {
        Storage storage = new Storage(length);
        Arrays.fill(storage.bytes, " ".getBytes(CS)[0]);
        return storage;
    }

    /** The COMMAREA before the caller's is copied in: spaces, with zeros in its one numeric item. */
    private static Storage blankCommarea() {
        Storage commarea = blank(84);
        Arrays.fill(commarea.bytes, 14, 24, "0".getBytes(CS)[0]);
        return commarea;
    }

    private static void write(Lgwebst5Dfhcommarea dto, Storage commarea) {
        if (dto == null) {
            return;
        }
        Cobol.move(dto.getCommaDataH() == null ? "" : dto.getCommaDataH(),
                Field.alphanumeric(commarea, 0, 14, false), CS);
        Cobol.move(dto.getCommaDataHigh() == null ? BigDecimal.ZERO
                : new BigDecimal(dto.getCommaDataHigh().toString()),
                Field.zoned(commarea, 14, 10, 0, false, false, false), CS);
    }

    private static void read(Lgwebst5Dfhcommarea dto, Storage commarea) {
        dto.setCommaDataH(Cobol.text(Field.alphanumeric(commarea, 0, 14, false), CS));
        dto.setCommaDataHigh(Cobol.num(Field.zoned(commarea, 14, 10, 0, false, false, false), CS).longValue());
    }

    public Lgwebst5Dfhcommarea handleTransaction(String transid, Lgwebst5Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.transaction(transid, request);
        region.run(task, PROGRAM, this::runTask);
        return task.returned(Lgwebst5Dfhcommarea.class);
    }

    public Lgwebst5Dfhcommarea handleTransaction(String transid, Lgwebst5Dfhcommarea request, byte[] area) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.transaction(transid, request, area);
        region.run(task, PROGRAM, this::runTask);
        lastAnswerBytes = task.returnedBytes();
        return task.returned(Lgwebst5Dfhcommarea.class);
    }

    /** The bytes the last byte-carrying handleTransaction's RETURN passed on (a copy; null: none). */
    public byte[] lastAnswerBytes() {
        return DetCics.copyBytes(lastAnswerBytes);
    }
}
