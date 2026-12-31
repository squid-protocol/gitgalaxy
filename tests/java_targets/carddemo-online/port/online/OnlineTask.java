package com.gitgalaxy.modernized.online;

import com.gitgalaxy.modernized.batch.Sysout;
import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.dto.screen.ScreenField;
import com.gitgalaxy.modernized.dto.screen.ScreenModel;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;

import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.time.LocalDateTime;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.function.Consumer;
import java.util.function.Function;

/** One pseudo-conversational task: the CICS commands CardDemo's screen programs give, over plain text. */
public final class OnlineTask {

    public static final Charset CHARSET = Cobol.recordCharset(CobolRecords.charset());
    private static final int LARGEST_COMMAREA = 32767;

    /** The program has given up control: a RETURN, a transfer to another program, or an abend. */
    private static final class Ended extends RuntimeException {
        Ended() {
            super(null, null, false, false);
        }
    }

    private final CicsTask task;
    private final SessionLayout<?> layout;
    private final CommareaBinding commarea;
    private final Storage received;
    private Runnable abendRoutine;

    private OnlineTask(CicsTask task, SessionLayout<?> layout, CommareaBinding commarea, Storage received) {
        this.task = task;
        this.layout = layout;
        this.commarea = commarea;
        this.received = received;
    }

    /**
     * Runs {@code program} as the task's program. {@code layout} is the session it keeps; {@code others} are
     * sessions a caller may hand it instead.
     */
    public static void run(CicsTask task, SessionLayout<?> layout, Consumer<OnlineTask> program,
            SessionLayout<?>... others) {
        Storage area = new Storage(LARGEST_COMMAREA);
        Arrays.fill(area.bytes, " ".getBytes(CHARSET)[0]);
        CommareaBinding commarea = CommareaBinding.of(task, area, CHARSET);
        take(commarea, layout);
        for (SessionLayout<?> other : others) {
            take(commarea, other);
        }
        commarea.bind();
        OnlineTask online = new OnlineTask(task, layout, commarea, area);
        commarea.run(() -> {
            try {
                program.accept(online);
            } catch (Ended ended) {
                // the program gave up control
            }
        });
        if (!task.ended()) {
            commarea.toCaller();
            task.returnTransid(null, null);
        }
    }

    private static <D> void take(CommareaBinding commarea, SessionLayout<D> layout) {
        commarea.typed(layout.type(), layout.width(), (dto, bytes) -> put(bytes, layout.text(dto)),
                (dto, bytes) -> layout.fill(dto, new String(bytes.bytes, 0, layout.width(), CHARSET)));
    }

    private static void put(Storage area, String text) {
        byte[] bytes = text.getBytes(CHARSET);
        System.arraycopy(bytes, 0, area.bytes, 0, bytes.length);
    }

    /** True when nothing was handed over: the user has just started the transaction. */
    public boolean isFirst() {
        return commarea.calen() == 0;
    }

    /** What the previous task or the calling program handed over. */
    public Session session() {
        return Session.parse(new String(received.bytes, 0, commarea.calen(), CHARSET), layout.width());
    }

    /** The key that started the task, such as {@code ENTER} or {@code PF3}. */
    public String key() {
        return task.aid() == null ? "" : task.aid();
    }

    /** The same, with PF13 to PF24 read as PF1 to PF12 (copybook CSSTRPFY). */
    public String foldedKey() {
        String key = key();
        int number = key.matches("PF\\d+") ? Integer.parseInt(key.substring(2)) : 0;
        return number > 12 ? "PF" + (number - 12) : key;
    }

    public LocalDateTime now() {
        return task.now();
    }

    public String applicationId() {
        return task.assignApplid();
    }

    public String systemId() {
        return task.assignSysid();
    }

    // ---- screens ----

    /** Reads what the user typed into {@code screen} and answers the response code; a screen with nothing typed is left as it was. */
    public int receive(Screen screen, String map, String mapset, List<ScreenField> fields,
            Class<? extends ScreenModel> type) {
        int planned = task.planned("RECEIVE-MAP", map)[0];
        Optional<? extends ScreenModel> typed = planned != 0 ? Optional.empty() : task.receive(map, mapset, type);
        if (typed.isEmpty()) {
            return planned != 0 ? planned : DetCics.resp("MAPFAIL");
        }
        screen.clear();
        int response = task.mapInputResp();
        Map<String, String> values = typed.get().screenValues();
        for (ScreenField field : fields) {
            String value = field.name() == null ? null : values.get(field.name());
            if (value != null) {
                screen.typed(field.name(), placed(value, field));
            }
        }
        return response;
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

    /** Sends a map; a response the program does not test takes its default action. */
    public void send(Screen screen, String map, String mapset, List<ScreenField> fields,
            Function<Map<String, String>, ? extends ScreenModel> model, String... options) {
        check(trySend(screen, map, mapset, fields, model, options));
    }

    /** Sends a map and answers the response code, for the programs that go on whatever it is. */
    public int trySend(Screen screen, String map, String mapset, List<ScreenField> fields,
            Function<Map<String, String>, ? extends ScreenModel> model, String... options) {
        Map<String, String> values = new LinkedHashMap<>();
        CicsTask.MapSubfields subfields = new CicsTask.MapSubfields();
        for (ScreenField field : fields) {
            String name = field.name();
            if (name == null) {
                continue;
            }
            values.put(name, screen.get(name, field.length()));
            if (screen.hasCursor(name)) {
                subfields.cursor(name);
            }
            subfields.attr(name, subfield(screen.attribute(name)));
            subfields.color(name, subfield(screen.colour(name)));
            subfields.hilight(name, subfield(screen.unset()));
            subfields.ps(name, subfield(screen.unset()));
        }
        int planned = task.planned("SEND-MAP", map)[0];
        if (planned == 0) {
            task.sendMap(map, mapset, model.apply(values), subfields, options);
        }
        return planned;
    }

    private static int subfield(char value) {
        return value == ' ' ? 0x40 : value & 0xFF;
    }

    public void sendText(String text, String... options) {
        int planned = task.planned("SEND-TEXT", "-")[0];
        if (planned == 0) {
            task.sendText(text, text.length(), options);
        }
        check(planned);
    }

    // ---- files ----

    public FileAnswer read(CardDemoFile<?> file, String key) {
        return answer(task.read(file.name(), () -> file.store(task).find(key.getBytes(CHARSET))));
    }

    public FileAnswer readForUpdate(CardDemoFile<?> file, String key) {
        return answer(task.readForUpdate(file.name(), () -> file.store(task).find(key.getBytes(CHARSET))));
    }

    private FileAnswer answer(CicsTask.FileRead<byte[]> read) {
        checkRunning();
        return new FileAnswer(read.resp(), read.resp2(),
                read.record() == null ? null : new String(read.record(), CHARSET));
    }

    public FileAnswer write(CardDemoFile<?> file, String key, String record) {
        DetCics.Store<?> store = file.store(task);
        return done(task.write(file.name(), store.exists(key.getBytes(CHARSET)),
                () -> store.store(record.getBytes(CHARSET))));
    }

    public FileAnswer rewrite(CardDemoFile<?> file, String record) {
        return done(task.rewrite(file.name(), () -> file.store(task).store(record.getBytes(CHARSET))));
    }

    /** Deletes the record that {@link #readForUpdate} read with {@code key}. */
    public FileAnswer deleteHeld(CardDemoFile<?> file, String key) {
        return done(task.deleteHeld(file.name(), () -> file.store(task).remove(key.getBytes(CHARSET))));
    }

    /** Places a browse at the first key not below {@code key}. */
    public FileAnswer startBrowse(CardDemoFile<?> file, String key) {
        return done(task.startbr(file.name(), key, false, () -> file.store(task).keys()));
    }

    public FileAnswer readNext(CardDemoFile<?> file, String key) {
        return browsed(file, task.readnext(file.name(), key));
    }

    public FileAnswer readPrevious(CardDemoFile<?> file, String key) {
        return browsed(file, task.readprev(file.name(), key));
    }

    private FileAnswer browsed(CardDemoFile<?> file, CicsTask.Browsed read) {
        checkRunning();
        String record = !read.normal() ? null
                : file.store(task).find(read.key().getBytes(CHARSET)).map(b -> new String(b, CHARSET)).orElse(null);
        return new FileAnswer(read.resp(), read.resp2(), record);
    }

    /** Ends the browse; the programs do not test the answer, so a failure here abends the task. */
    public void endBrowse(CardDemoFile<?> file) {
        check(task.endbr(file.name()));
    }

    /** A command can abend the task whatever response the program asked for. */
    private void checkRunning() {
        String exit = task.abendExit();
        if (exit != null || task.ended()) {
            stopped(exit);
        }
    }

    private FileAnswer done(int response) {
        checkRunning();
        return new FileAnswer(response, task.resp2(), null);
    }

    /** Writes one record to a transient data queue. */
    public FileAnswer writeQueue(String queue, String record) {
        return done(task.writeqTd(queue, record));
    }

    /** Tells the operator about a response the program has no rule for. */
    public void logFailure(FileAnswer answer) {
        log("RESP:" + Sysout.number(BigDecimal.valueOf(answer.response()), 9, 0, true)
                + "REAS:" + Sysout.number(BigDecimal.valueOf(answer.reason()), 9, 0, true));
    }

    /** Writes one line to the job log. */
    public void log(String line) {
        Sysout.display(line);
    }

    /** Makes what the task changed permanent. */
    public void commit() {
        int planned = task.planned("SYNCPOINT", "-")[0];
        if (planned == 0) {
            task.syncpoint();
        }
        check(planned);
    }

    /** Undoes what the task changed since the last {@link #commit}. */
    public void rollback() {
        int planned = task.planned("ROLLBACK", "-")[0];
        if (planned == 0) {
            task.rollback();
        }
        check(planned);
    }

    // ---- leaving the program ----

    /** Ends the task with nothing to follow. */
    public void end() {
        task.returnTransid(null, null);
        throw new Ended();
    }

    /** Ends the task; the next key pressed starts {@code transaction} with {@code session}. */
    public void returnTo(String transaction, Session session) {
        String area = session.format();
        task.returnTransid(transaction, layout.object(area), null, area.getBytes(CHARSET));
        throw new Ended();
    }

    /** The same, with the session at the start of a COMMAREA of {@code length} bytes, the rest spaces. */
    public void returnTo(String transaction, Session session, int length) {
        String area = session.format();
        byte[] wide = Text.fit(area, length).getBytes(CHARSET);
        commarea.toCaller();
        Object kept = layout.object(Text.fit(area, layout.width()));
        task.returnTransid(transaction, DetCics.commareaOut(kept, Field.group(Storage.of(wide), 0, length), length,
                layout.width(), CHARSET), length);
        throw new Ended();
    }

    /**
     * Hands control to {@code program} for good; a program the region cannot start abends the task. With no
     * {@code session} (null) the program starts as if the user had just called it up.
     */
    public void transferTo(String program, Session session) {
        fail(attemptTransfer(program, session));
    }

    /** The same, without this program's own part of the session. */
    public void transferPlainTo(String program, Session session) {
        fail(attemptTransfer(program, SessionLayout.PLAIN, session.format().substring(0, Session.SHARED_WIDTH)));
    }

    /** The same, but comes back when {@code program} is not installed; any other failure abends the task. */
    public void transferIfInstalled(String program, Session session) {
        String response = attemptTransfer(program, session);
        if (!"PGMIDERR".equals(response)) {
            fail(response);
        }
    }

    private String attemptTransfer(String program, Session session) {
        return attemptTransfer(program, layout, session == null ? null : session.format());
    }

    private String attemptTransfer(String program, SessionLayout<?> passed, String area) {
        String response = area == null ? task.xctl(program.strip(), null)
                : task.xctl(program.strip(), passed.object(area), null, area.getBytes(CHARSET));
        if ("NORMAL".equals(response)) {
            throw new Ended();
        }
        return response;
    }

    public boolean isInstalled(String program) {
        return task.inquireProgram(program.strip()) == 0;
    }

    /** A response the program does not test takes CICS's default action: the task abends. */
    public void check(int response) {
        if (response != 0) {
            fail(DetCics.condition(response));
        }
    }

    public void fail(String condition) {
        stopped(task.abendOnCondition(condition));
    }

    /** From now on an abend runs {@code routine} instead of ending the task (HANDLE ABEND). */
    public void onAbend(Runnable routine) {
        abendRoutine = routine;
        task.handleAbend("ABEND-ROUTINE");
    }

    /** The abend routine of the card and account screens: a line that names the program, then abend 9999. */
    public void reportAbend(String code, String program, String message, String... options) {
        String line = Text.fit(code, 4) + Text.fit(program, 8) + " ".repeat(50) + Text.fit(message, 72);
        if (task.planned("SEND-TEXT", "-")[0] == 0) {
            task.sendText(line, line.length(), options);
        }
        abend("9999");
    }

    /** Ends the conversation with a line of text; when that line cannot be sent, {@code program} abends with 0001. */
    public void giveUp(String program, String message) {
        onAbend(() -> reportAbend("0001", program, ""));
        sendText(Text.fit(message, Messages.WIDTH), "ERASE", "FREEKB");
        end();
    }

    /** Abends the task with {@code code}, whatever {@link #onAbend} asked for. */
    public void abend(String code) {
        task.handleAbendCancel();
        stopped(task.abend(code));
    }

    private void stopped(String exit) {
        if (exit != null) {
            abendRoutine.run();
        }
        throw DetCics.abended(task, commarea::toCaller, Ended::new);
    }
}
