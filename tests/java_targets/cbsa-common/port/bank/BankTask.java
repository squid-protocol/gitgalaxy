package com.gitgalaxy.modernized.bank;

import com.gitgalaxy.modernized.batch.Sysout;
import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.dto.contract.AbndprocDfhcommarea;
import com.gitgalaxy.modernized.dto.screen.ScreenField;
import com.gitgalaxy.modernized.dto.screen.ScreenModel;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.entity.vsam.OutputData;

import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Optional;
import java.util.function.BiConsumer;

/** One CICS task of a bank program: its request and reply, and the commands it gives. */
public final class BankTask {

    /** The branch this region serves (copybook SORTCODE): programs use it whatever sort code the request names. */
    public static final int SORT_CODE = 987654;

    public static final Charset CHARSET = Cobol.recordCharset(CobolRecords.charset());
    private static final int LARGEST_COMMAREA = 32767;

    /** The program has given up control: a RETURN or an abend. */
    private static final class Ended extends RuntimeException {
        Ended() {
            super(null, null, false, false);
        }
    }

    private final CicsTask task;
    private final String program;
    private final Runnable toCaller;

    private BankTask(CicsTask task, String program, Runnable toCaller) {
        this.task = task;
        this.program = program;
        this.toCaller = toCaller;
    }

    /** Runs a service: {@code rules} gets the request and changes it into the reply. Answers the area as it was left. */
    public static <D> Storage serve(CicsTask task, String program, AreaLayout<D> layout, BiConsumer<BankTask, D> rules) {
        return serve(task, program, layout, layout.width(), rules);
    }

    /** The same, for a service that only needs the first {@code needed} bytes; the fields after them may be null. */
    public static <D> Storage serve(CicsTask task, String program, AreaLayout<D> layout, int needed,
            BiConsumer<BankTask, D> rules) {
        Storage area = new Storage(LARGEST_COMMAREA);
        Arrays.fill(area.bytes, " ".getBytes(CHARSET)[0]);
        CommareaBinding commarea = CommareaBinding.of(task, area, CHARSET)
                .typed(layout.type(), layout.width(), layout::write, layout::fill).bind();
        commarea.run(() -> {
            if (area.bytes.length < needed) {
                throw new IndexOutOfBoundsException("the request ends after " + area.bytes.length + " bytes");
            }
            D request = layout.read(area);
            try {
                rules.accept(new BankTask(task, program, () -> {
                    layout.update(request, area);
                    commarea.toCaller();
                }), request);
            } catch (Ended ended) {
                // the program gave up control
            }
            layout.update(request, area);
        });
        if (!task.ended()) {
            commarea.toCaller();
            task.returnTransid(null, null);
        }
        return area;
    }

    /**
     * Runs one step of a conversation: {@code program} gets what the last step kept, or null when the user has just
     * started the transaction.
     */
    public static <D> void converse(CicsTask task, String program, AreaLayout<D> layout,
            BiConsumer<BankTask, D> step) {
        Storage area = new Storage(LARGEST_COMMAREA);
        Arrays.fill(area.bytes, " ".getBytes(CHARSET)[0]);
        CommareaBinding commarea = CommareaBinding.of(task, area, CHARSET)
                .typed(layout.type(), layout.width(), layout::write, layout::fill).bind();
        commarea.run(() -> {
            try {
                step.accept(new BankTask(task, program, commarea::toCaller),
                        commarea.calen() == 0 ? null : layout.read(area));
            } catch (Ended ended) {
                // the program gave up control
            }
        });
    }

    public long taskNumber() {
        return task.taskNumber();
    }

    /** Milliseconds as CICS counts them (ASKTIME). */
    public long clock() {
        return task.asktime();
    }

    public void log(String line) {
        Sysout.display(line);
    }

    // ---- the customer file ----

    public FileAnswer<OutputData> readCustomerForUpdate(CustomerFile file, String number) {
        CicsTask.FileRead<byte[]> read = task.readForUpdate(CustomerFile.NAME,
                () -> file.store(task).find(CustomerFile.key(SORT_CODE, number)));
        checkRunning();
        return new FileAnswer<>(read.resp(), read.record() == null ? null : CustomerFile.customer(read.record()));
    }

    public FileAnswer<OutputData> rewriteCustomer(CustomerFile file, OutputData customer) {
        int response = task.rewrite(CustomerFile.NAME, () -> file.store(task).store(CustomerFile.bytes(customer)));
        checkRunning();
        return new FileAnswer<>(response, customer);
    }

    // ---- the terminal ----

    /** The key that started the task, such as {@code ENTER} or {@code PF3}. */
    public String key() {
        return task.aid() == null ? "" : task.aid();
    }

    /** Reads what the user typed; a failure is logged as {@code step} and abends the task. */
    public Screen receive(ScreenMap map, String abendCode, String step) {
        int planned = task.planned("RECEIVE-MAP", map.map())[0];
        Optional<? extends ScreenModel> typed = planned != 0 ? Optional.empty()
                : task.receive(map.map(), map.mapset(), map.type());
        int response = planned != 0 ? planned : typed.isPresent() ? task.mapInputResp() : DetCics.resp("MAPFAIL");
        Screen screen = new Screen().clear();
        typed.ifPresent(model -> {
            for (ScreenField field : map.fields()) {
                String value = field.name() == null ? null : model.screenValues().get(field.name());
                if (value != null) {
                    screen.typed(field.name(), placed(value, field));
                }
            }
        });
        giveUpUnlessNormal(new int[] {response, 0}, abendCode, step);
        return screen;
    }

    /** Text goes to the left of its field; a field the map justifies gets it at the right, after zeros or spaces. */
    private static String placed(String typed, ScreenField field) {
        if (field.justify() == null || !field.justify().startsWith("RIGHT")) {
            return Text.fit(typed, field.length());
        }
        String filler = field.justify().equals("RIGHT,ZERO") ? "0" : " ";
        String filled = filler.repeat(field.length()) + typed.stripTrailing();
        return filled.substring(filled.length() - field.length());
    }

    /** Sends the screen; a failure is logged as {@code step} and abends the task. */
    public void send(ScreenMap map, Screen screen, String abendCode, String step, String... options) {
        Map<String, String> values = new LinkedHashMap<>();
        CicsTask.MapSubfields subfields = new CicsTask.MapSubfields();
        for (ScreenField field : map.fields()) {
            String name = field.name();
            if (name == null) {
                continue;
            }
            values.put(name, screen.get(name, field.length()));
            if (screen.hasCursor(name)) {
                subfields.cursor(name);
            }
            subfields.attr(name, screen.attribute(name) & 0xFF);
            subfields.color(name, screen.colour(name) & 0xFF);
            subfields.hilight(name, screen.unset() & 0xFF);
            subfields.ps(name, screen.unset() & 0xFF);
        }
        int[] planned = task.planned("SEND-MAP", map.map());
        if (planned[0] == 0) {
            task.sendMap(map.map(), map.mapset(), map.model().apply(values), subfields, options);
        }
        giveUpUnlessNormal(planned, abendCode, step);
    }

    public void sendText(String text, String abendCode, String step) {
        int[] planned = task.planned("SEND-TEXT", "-");
        if (planned[0] == 0) {
            task.sendText(text, text.length(), "ERASE", "FREEKB");
        }
        giveUpUnlessNormal(planned, abendCode, step);
    }

    public void clearScreen() {
        task.sendControl(null, "ERASE", "FREEKB");
    }

    /** What is left of a typed number without its punctuation (BIF DEEDIT): digits, zeros in front. */
    public static String withoutPunctuation(String typed) {
        Field field = Field.alphanumeric(Storage.of(typed.getBytes(CHARSET)), 0, typed.length(), false);
        DetCics.deedit(field, typed.length(), CHARSET, DetCics.region("IBM037"));
        return new String(field.storage().bytes, CHARSET);
    }

    // ---- leaving the program ----

    /** Ends the conversation. */
    public void end() {
        toCaller.run();
        task.returnTransid(null, null);
        throw new Ended();
    }

    /** Ends the task and starts {@code transaction} at once; comes back when CICS refuses. */
    public void startAtOnce(String transaction) {
        if (task.returnImmediate(transaction, null, null)[0] == 0) {
            toCaller.run();
            throw new Ended();
        }
    }

    /** Ends the task; the next key pressed starts {@code transaction} with what {@code kept} holds. */
    public <D> void returnTo(String transaction, AreaLayout<D> layout, D kept, String abendCode, String step) {
        Storage bytes = layout.bytes(kept);
        int[] response = task.returnTransidResp(transaction, layout.read(bytes), layout.width(), bytes.bytes);
        if (response[0] == 0) {
            toCaller.run();
            throw new Ended();
        }
        giveUpUnlessNormal(response, abendCode, step);
    }

    private void giveUpUnlessNormal(int[] response, String abendCode, String step) {
        if (response[0] != 0) {
            report(Incident.ofCommand(abendCode, response[0], response[1], step));
            abend(abendCode);
        }
    }

    // ---- other programs ----

    /** Calls {@code target}; {@code area} is the request, and holds the reply when the response is 0. */
    public <D> int link(String target, AreaLayout<D> layout, D area) {
        Storage bytes = layout.bytes(area);
        D passed = layout.read(bytes);
        int response = DetCics.resp(task.link(target, passed, layout.width(), bytes.bytes));
        checkRunning();
        if (response == 0) {
            if (!task.linkAreaBack()) {
                layout.write(passed, bytes);
            }
            layout.fill(area, bytes);
        }
        return response;
    }

    /** The reason code of the last {@link #link}. */
    public int linkReason() {
        return task.transferResp2();
    }

    /** Has ABNDPROC write {@code incident} to the abend log. */
    public void report(Incident incident) {
        long now = task.asktime();
        String time = CicsTask.formatTime(now, "");
        AbndprocDfhcommarea entry = new AbndprocDfhcommarea();
        entry.setAbndUtimeKey(now);
        entry.setAbndTasknoKey((int) (task.taskNumber() % 10_000));
        entry.setAbndApplid(task.assignApplid());
        entry.setAbndTranid(task.transid());
        entry.setAbndDate(CicsTask.formatDate(now, "DDMMYYYY", "/"));
        // every bank program logs hh:mm:mm: the minutes stand where the seconds should
        entry.setAbndTime(time.substring(0, 2) + ":" + time.substring(2, 4) + ":" + time.substring(2, 4));
        entry.setAbndCode(incident.abendCode());
        entry.setAbndProgram(program);
        entry.setAbndRespcode(incident.response());
        entry.setAbndResp2Code(incident.reason());
        entry.setAbndSqlcode(incident.sqlCode());
        entry.setAbndFreeform(incident.message());
        int response = link("ABNDPROC", Incident.LAYOUT, entry);
        if (response != 0) {
            stopped(task.abendOnCondition(DetCics.condition(response)));
        }
    }

    public void abend(String code) {
        stopped(task.abend(code));
    }

    /** A command can abend the task whatever response the program asked for. */
    private void checkRunning() {
        if (task.abendExit() != null || task.ended()) {
            stopped(task.abendExit());
        }
    }

    private void stopped(String exit) {
        if (exit != null) {
            throw new IllegalStateException("an abend exit in a program that sets none: " + exit);
        }
        throw DetCics.abended(task, toCaller, Ended::new);
    }
}
