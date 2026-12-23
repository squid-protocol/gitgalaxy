package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.dto.contract.Lgastat1ChannelIn;
import com.gitgalaxy.modernized.dto.contract.Lgastat1Dfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.statistics.StatisticsCounter;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.Optional;
import org.springframework.stereotype.Service;

/**
 * GenApp's transaction statistics (CICS program LGASTAT1): counts one finished request in its counter of the pool
 * GENA (statistics.StatisticsCounter). The request and its result come from an event's two containers, or from a
 * caller's COMMAREA. The first count after a reset also records when counting started, in the queue GENASTRT.
 */
@Service
public class Lgastat1Service {

    static final String PROGRAM = "LGASTAT1";
    static final String START_QUEUE = "GENASTRT";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final Charset REGION = DetCics.region("IBM037");
    private static final int COMMAREA_LENGTH = 32500;
    private static final int START_ITEM_LENGTH = 16;

    private byte[] lastAnswerBytes;

    /** The rule of the program, over its ports. */
    static final class TransactionStatistics {

        /** A finished request and its return code, as they were handed over. */
        record Outcome(String request, String result) {}

        /** Who hands the outcome over: an event's containers, or a COMMAREA. */
        interface Source {
            /** Empty when there is neither. */
            Optional<Outcome> outcome();
        }

        /** The queue that holds when the counting started. */
        interface StartRecord {
            boolean missing();

            void writeNow();
        }

        interface Counters {
            void count(StatisticsCounter counter);
        }

        static void run(Source source, StartRecord start, Counters counters) {
            source.outcome().ifPresent(outcome -> {
                if (start.missing()) {
                    start.writeNow();
                }
                counters.count(StatisticsCounter.counting(outcome.request(), outcome.result()));
            });
        }
    }

    /** One task of the program. */
    public void runTask(CicsTask task) {
        boolean truncBinary = Cobol.swapTruncBinary(true);  // TRUNC(STD), NUMPROC(NOPFD)
        boolean numprocPfd = Cobol.swapNumprocPfd(false);
        try {
            Request request = new Request(task);
            request.binding.run(() -> TransactionStatistics.run(request, request, request));
            if (!task.ended()) {
                request.binding.toCaller();
                task.returnTransid(null, null);
            }
        } finally {
            Cobol.swapTruncBinary(truncBinary);
            Cobol.swapNumprocPfd(numprocPfd);
        }
    }

    /** One task's COMMAREA and EXEC CICS commands: the byte boundary of the rule. */
    private static final class Request implements TransactionStatistics.Source,
            TransactionStatistics.StartRecord, TransactionStatistics.Counters {
        private final CicsTask task;
        private final Storage area = blankCommarea();
        private final CommareaBinding binding;

        Request(CicsTask task) {
            this.task = task;
            this.binding = CommareaBinding.of(task, area, CS)
                    .typed(Lgastat1Dfhcommarea.class, COMMAREA_LENGTH,
                            Lgastat1Service::write, Lgastat1Service::read)
                    .bind();
        }

        @Override
        public Optional<TransactionStatistics.Outcome> outcome() {
            Field request = blankItem(6);
            Field result = blankItem(2);
            get("DFHEP.DATA.00001", request);
            // Only the second GET's response is tested.
            if (get("DFHEP.DATA.00002", result) == 0) {
                return Optional.of(new TransactionStatistics.Outcome(
                        Cobol.text(request, CS), Cobol.text(result, CS)));
            }
            // EIBCALEN is a halfword, and TRUNC(STD) keeps its last four digits.
            if (binding.calen() % 10_000 == 0) {
                return Optional.empty();
            }
            return Optional.of(new TransactionStatistics.Outcome(
                    Cobol.moveText(Field.alphanumeric(area, 0, 6, false), 6, CS),
                    Cobol.moveText(Field.zoned(area, 6, 2, 0, false, false, false), 2, CS)));
        }

        /** GET CONTAINER INTO; what the container does not fill stays blank. */
        private int get(String container, Field into) {
            CicsTask.ContainerResult got =
                    task.getContainer(null, container, DetCics.containerLimit(into, into.length()));
            if (got.data() != null) {
                DetCics.put(into, got.data());
            }
            return DetCics.resp(got.resp());
        }

        /** READQ TS NEXT; QIDERR says the queue does not exist. */
        @Override
        public boolean missing() {
            return DetCics.resp(task.readqTsNext(START_QUEUE, START_ITEM_LENGTH).resp()) == 44;
        }

        /** The date (ddmmyyyy), two spaces and the time; ABSTIME is a fullword held to eight digits. */
        @Override
        public void writeNow() {
            long abstime = task.asktime() % 100_000_000L;
            String item = Cobol.fit(CicsTask.formatDate(abstime, "DDMMYYYY", ""), 8) + "  "
                    + Cobol.fit(CicsTask.formatTime(abstime, ""), 6);
            byte[] from = item.getBytes(CS);
            Field field = Field.alphanumeric(Storage.of(from), 0, from.length, false);
            task.writeqTs(START_QUEUE, DetCics.toRegion(
                    DetCics.padded(field, START_ITEM_LENGTH, "WRITEQ TS", CS), CS, REGION));
        }

        /** GET COUNTER: takes the next number; the number and the response are not used. */
        @Override
        public void count(StatisticsCounter counter) {
            String name = counter.counterName();
            long[] got = task.getCounter(StatisticsCounter.POOL, name);
            task.fullwordGet(StatisticsCounter.POOL, name, got);
        }
    }

    private static Field blankItem(int length) {
        Storage storage = new Storage(length);
        Arrays.fill(storage.bytes, " ".getBytes(CS)[0]);
        return Field.alphanumeric(storage, 0, length, false);
    }

    /** The COMMAREA before the caller's is copied in: spaces, with zeros in its numeric items. */
    private static Storage blankCommarea() {
        Storage area = new Storage(COMMAREA_LENGTH);
        Arrays.fill(area.bytes, " ".getBytes(CS)[0]);
        Arrays.fill(area.bytes, 6, 18, "0".getBytes(CS)[0]);
        return area;
    }

    private static void write(Lgastat1Dfhcommarea dto, Storage area) {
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

    private static void read(Lgastat1Dfhcommarea dto, Storage area) {
        dto.setCaRequestId(Cobol.text(Field.alphanumeric(area, 0, 6, false), CS));
        dto.setCaReturnCode(Cobol.num(Field.zoned(area, 6, 2, 0, false, false, false), CS).intValue());
        dto.setCaCustomerNum(Cobol.num(Field.zoned(area, 8, 10, 0, false, false, false), CS).longValue());
        dto.setCaRequestSpecific(
                Cobol.text(Field.alphanumeric(area, 18, COMMAREA_LENGTH - 18, false), CS));
    }

    private static BigDecimal number(Number value) {
        return value == null ? BigDecimal.ZERO : new BigDecimal(value.toString());
    }

    public Lgastat1Dfhcommarea handleTransaction(String transid, Lgastat1Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.transaction(transid, request);
        region.run(task, PROGRAM, this::runTask);
        return task.returned(Lgastat1Dfhcommarea.class);
    }

    public Lgastat1Dfhcommarea handleTransaction(String transid, Lgastat1Dfhcommarea request, byte[] area) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.transaction(transid, request, area);
        region.run(task, PROGRAM, this::runTask);
        lastAnswerBytes = task.returnedBytes();
        return task.returned(Lgastat1Dfhcommarea.class);
    }

    /** The bytes the last byte-carrying handleTransaction's RETURN passed on (a copy; null: none). */
    public byte[] lastAnswerBytes() {
        return DetCics.copyBytes(lastAnswerBytes);
    }

    public void handleChannel(Lgastat1ChannelIn request) {
        throw new UnsupportedOperationException(
                "handleChannel: a channel entry has no task facade; the program runs as runTask or "
                        + "handleTransaction / handleLink");
    }
}
