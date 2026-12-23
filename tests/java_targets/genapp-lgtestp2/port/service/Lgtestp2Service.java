package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.cobolrt.cics.DetJustify;
import com.gitgalaxy.modernized.dto.contract.Lgapol01Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgdpol01Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgipol01Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgtestp2CommArea;
import com.gitgalaxy.modernized.dto.contract.Lgupol01Dfhcommarea;
import com.gitgalaxy.modernized.dto.screen.Ssmapp2Screen;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Optional;
import java.util.function.Consumer;
import org.springframework.stereotype.Service;

/**
 * LGTESTP2 (lgtestp2.cbl): the life policy menu, transaction SSP2.
 *
 * <p>The menu's rules are {@link LifePolicyMenu}: which option links which program with which values, and what
 * the screen then says. It holds the screen and the COMMAREA, and reaches the terminal and the other programs
 * only through its ports.
 */
@Service
public class Lgtestp2Service {

    private static final String PROGRAM = "LGTESTP2";
    private static final String TRANSID = "SSP2";
    private static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final int AREA = 32500;

    private final CicsTaskFactory cicsTasks;
    private byte[] lastAnswerBytes;

    public Lgtestp2Service(CicsTaskFactory cicsTasks) {
        this.cicsTasks = cicsTasks;
    }

    /** The menu program: one task answers one screen, or shows the first one. */
    static final class LifePolicyMenu {

        /** The map's named fields, in screen order; a numeric field is right-justified with zeros on input. */
        enum Item {
            PNO("ENP2PNO", 10, true),
            CNO("ENP2CNO", 10, true),
            IDA("ENP2IDA", 10, false),
            EDA("ENP2EDA", 10, false),
            FNM("ENP2FNM", 10, false),
            TER("ENP2TER", 2, false),
            SUM("ENP2SUM", 6, true),
            LIF("ENP2LIF", 25, true),
            WPR("ENP2WPR", 1, false),
            EQU("ENP2EQU", 1, false),
            MAN("ENP2MAN", 1, false),
            OPT("ENP2OPT", 1, true),
            ERROR("ERP2FLD", 40, false);

            final String field;
            final int width;
            final boolean numeric;

            Item(String field, int width, boolean numeric) {
                this.field = field;
                this.width = width;
                this.numeric = numeric;
            }
        }

        /**
         * The symbolic map: SSMAPP2I and SSMAPP2O share their storage, so what a RECEIVE leaves in a field is
         * what the next SEND carries. Each field has its data, its length (-1: the cursor) and its attribute byte.
         */
        static final class Screen {
            private final String[] data = new String[Item.values().length];
            private final int[] length = new int[Item.values().length];
            private final char[] attribute = new char[Item.values().length];

            Screen() {
                clearForInput();
            }

            /** INITIALIZE SSMAPP2I: spaces, no lengths, blank attributes. */
            void initialise() {
                for (Item item : Item.values()) {
                    data[item.ordinal()] = " ".repeat(item.width);
                }
                Arrays.fill(length, 0);
                Arrays.fill(attribute, ' ');
            }

            /** What a RECEIVE leaves of a field nothing was typed in: LOW-VALUES throughout. */
            void clearForInput() {
                for (Item item : Item.values()) {
                    data[item.ordinal()] = "\0".repeat(item.width);
                }
                Arrays.fill(length, 0);
                Arrays.fill(attribute, '\0');
            }

            String get(Item item) {
                return data[item.ordinal()];
            }

            /** MOVE an alphanumeric value: truncated or padded with spaces. */
            void set(Item item, String value) {
                data[item.ordinal()] = fit(value, item.width);
            }

            void received(Item item, String bytes, int typed) {
                data[item.ordinal()] = bytes;
                length[item.ordinal()] = typed;
            }

            void cursor(Item item) {
                length[item.ordinal()] = -1;
            }

            boolean cursorOn(Item item) {
                return length[item.ordinal()] == -1;
            }

            char attribute(Item item) {
                return attribute[item.ordinal()];
            }
        }

        /** COMM-AREA: the request every policy program is linked with, as its bytes. */
        static final class CommArea {
            final byte[] bytes;
            private final Charset charset;

            CommArea(int length, Charset charset) {
                this.bytes = new byte[length];
                this.charset = charset;
                initialise();
            }

            /** INITIALIZE COMM-AREA: spaces, and zeros in CA-RETURN-CODE and CA-CUSTOMER-NUM. */
            void initialise() {
                Arrays.fill(bytes, (byte) ' ');
                Arrays.fill(bytes, 6, 18, (byte) '0');
            }

            String get(Ca item) {
                return new String(bytes, item.at, item.length, charset);
            }

            void set(Ca item, String value) {
                byte[] text = fit(value, item.length).getBytes(charset);
                System.arraycopy(text, 0, bytes, item.at, item.length);
            }
        }

        /** The COMMAREA items the menu reads or writes (lgcmarea.cpy, the life policy layout). */
        enum Ca {
            REQUEST_ID(0, 6), RETURN_CODE(6, 2), CUSTOMER_NUM(8, 10), POLICY_NUM(18, 10), ISSUE_DATE(28, 10),
            EXPIRY_DATE(38, 10), BROKER_ID(74, 10), BROKERS_REF(84, 10), PAYMENT(94, 6),
            WITH_PROFITS(100, 1), EQUITIES(101, 1), MANAGED_FUND(102, 1), FUND_NAME(103, 10), TERM(113, 2),
            SUM_ASSURED(115, 6), LIFE_ASSURED(121, 31);

            final int at;
            final int length;

            Ca(int at, int length) {
                this.at = at;
                this.length = length;
            }
        }

        /** What the RECEIVE led to: the input, the CLEAR key, or the end (PF3, or nothing to receive). */
        enum Input { RECEIVED, CLEAR, END }

        /** The terminal the menu runs on. */
        interface Terminal {
            /** The first screen: SEND MAP with ERASE. */
            void show(Screen screen);

            void send(Screen screen);

            /** SEND MAP with CURSOR. */
            void sendWithCursor(Screen screen);

            /** SEND MAP MAPONLY: the empty map, only the fields' attributes from the program. */
            void sendEmptyMap(Screen screen);

            Input receive(Screen screen);

            void sendText(String text);
        }

        /** The other programs and the unit of work. */
        interface Programs {
            void link(String program, CommArea area);

            void rollback();
        }

        /** The COBOL moves between a number and its characters. */
        interface Numbers {
            /** MOVE alphanumeric TO PIC 9(n). */
            void toNumber(CommArea area, Ca item, String value);

            /** MOVE PIC 9(n) TO alphanumeric. */
            String text(CommArea area, Ca item, int width);

            boolean positive(CommArea area, Ca item);

            int value(CommArea area, Ca item);
        }

        /** How the task ends: RETURN TRANSID with the COMMAREA, or a plain RETURN. */
        enum Next { SAME_TRANSACTION, END }

        private final Terminal terminal;
        private final Programs programs;
        private final Numbers numbers;
        private final Screen screen = new Screen();

        LifePolicyMenu(Terminal terminal, Programs programs, Numbers numbers) {
            this.terminal = terminal;
            this.programs = programs;
            this.numbers = numbers;
        }

        /** {@code commAreaPassed}: EIBCALEN &gt; 0, the menu is on the screen already. */
        Next run(boolean commAreaPassed, CommArea area) {
            if (!commAreaPassed) {
                showFirstScreen(area);
            }
            Input input = terminal.receive(screen);
            if (input != Input.RECEIVED) {
                return leave(input);
            }
            switch (screen.get(Item.OPT)) {
                case "1":
                    return inquire(area);
                case "2":
                    return add(area);
                case "3":
                    return delete(area);
                case "4":
                    return update(area);
                default:
                    screen.set(Item.ERROR, "Please enter a valid option");
                    screen.cursor(Item.OPT);
                    terminal.sendWithCursor(screen);
                    return Next.SAME_TRANSACTION;
            }
        }

        private void showFirstScreen(CommArea area) {
            screen.initialise();
            area.initialise();
            screen.set(Item.CNO, "0000000000");
            screen.set(Item.PNO, "0000000000");
            terminal.show(screen);
        }

        /** PF3 and MAPFAIL end the transaction; CLEAR redraws the empty menu. */
        private Next leave(Input input) {
            if (input == Input.END) {
                terminal.sendText("Transaction ended       ");
                return Next.END;
            }
            screen.initialise();
            terminal.sendEmptyMap(screen);
            return Next.SAME_TRANSACTION;
        }

        private Next inquire(CommArea area) {
            if (!fetchPolicy(area)) {
                return fail(area, "No data was returned.");
            }
            showPolicy(area);
            terminal.send(screen);
            return Next.SAME_TRANSACTION;
        }

        private Next add(CommArea area) {
            area.set(Ca.REQUEST_ID, "01AEND");
            readPolicy(area);
            programs.link("LGAPOL01", area);
            if (numbers.positive(area, Ca.RETURN_CODE)) {
                programs.rollback();
                // NO-ADD puts "Customer does not exist" / "Error Adding Life Policy" in ERP1FLDO, a field of
                // SSMAPP1: the screen sent has the message line it already had
                return fail(area, screen.get(Item.ERROR));
            }
            screen.set(Item.FNM, area.get(Ca.FUND_NAME));
            return confirm(area, "New Life Policy Inserted");
        }

        private Next delete(CommArea area) {
            area.set(Ca.REQUEST_ID, "01DEND");
            selectPolicy(area);
            programs.link("LGDPOL01", area);
            if (numbers.positive(area, Ca.RETURN_CODE)) {
                programs.rollback();
                return fail(area, "Error Deleting Life Policy");
            }
            for (Item item : new Item[] {Item.IDA, Item.EDA, Item.FNM, Item.TER, Item.SUM, Item.LIF, Item.WPR,
                    Item.MAN, Item.EQU}) {
                screen.set(item, "");
            }
            screen.set(Item.ERROR, "Life Policy Deleted");
            terminal.send(screen);
            return Next.SAME_TRANSACTION;
        }

        /** Shows the policy, receives the changes and sends them on; a failed update is not rolled back. */
        private Next update(CommArea area) {
            if (!fetchPolicy(area)) {
                return fail(area, "No data was returned.");
            }
            showPolicy(area);
            terminal.send(screen);
            Input input = terminal.receive(screen);
            if (input != Input.RECEIVED) {
                return leave(input);
            }
            area.set(Ca.REQUEST_ID, "01UEND");
            readPolicy(area);
            programs.link("LGUPOL01", area);
            if (numbers.positive(area, Ca.RETURN_CODE)) {
                return fail(area, "Error Updating Life Policy");
            }
            return confirm(area, "Life Policy Updated");
        }

        private boolean fetchPolicy(CommArea area) {
            area.set(Ca.REQUEST_ID, "01IEND");
            selectPolicy(area);
            programs.link("LGIPOL01", area);
            return !numbers.positive(area, Ca.RETURN_CODE);
        }

        private void selectPolicy(CommArea area) {
            numbers.toNumber(area, Ca.CUSTOMER_NUM, screen.get(Item.CNO));
            numbers.toNumber(area, Ca.POLICY_NUM, screen.get(Item.PNO));
        }

        /** The new policy's values from the screen; the policy number is not moved. */
        private void readPolicy(CommArea area) {
            numbers.toNumber(area, Ca.CUSTOMER_NUM, screen.get(Item.CNO));
            numbers.toNumber(area, Ca.PAYMENT, "0");
            numbers.toNumber(area, Ca.BROKER_ID, "0");
            area.set(Ca.BROKERS_REF, "");
            area.set(Ca.ISSUE_DATE, screen.get(Item.IDA));
            area.set(Ca.EXPIRY_DATE, screen.get(Item.EDA));
            area.set(Ca.FUND_NAME, screen.get(Item.FNM));
            numbers.toNumber(area, Ca.TERM, screen.get(Item.TER));
            numbers.toNumber(area, Ca.SUM_ASSURED, screen.get(Item.SUM));
            area.set(Ca.LIFE_ASSURED, screen.get(Item.LIF));
            area.set(Ca.WITH_PROFITS, screen.get(Item.WPR));
            area.set(Ca.MANAGED_FUND, screen.get(Item.MAN));
            area.set(Ca.EQUITIES, screen.get(Item.EQU));
        }

        private void showPolicy(CommArea area) {
            screen.set(Item.IDA, area.get(Ca.ISSUE_DATE));
            screen.set(Item.EDA, area.get(Ca.EXPIRY_DATE));
            screen.set(Item.FNM, area.get(Ca.FUND_NAME));
            screen.set(Item.TER, numbers.text(area, Ca.TERM, Item.TER.width));
            screen.set(Item.SUM, numbers.text(area, Ca.SUM_ASSURED, Item.SUM.width));
            screen.set(Item.LIF, area.get(Ca.LIFE_ASSURED));
            screen.set(Item.WPR, area.get(Ca.WITH_PROFITS));
            screen.set(Item.MAN, area.get(Ca.MANAGED_FUND));
            screen.set(Item.EQU, area.get(Ca.EQUITIES));
        }

        private Next confirm(CommArea area, String message) {
            screen.set(Item.CNO, numbers.text(area, Ca.CUSTOMER_NUM, Item.CNO.width));
            screen.set(Item.PNO, numbers.text(area, Ca.POLICY_NUM, Item.PNO.width));
            screen.set(Item.OPT, " ");
            screen.set(Item.ERROR, message);
            terminal.send(screen);
            return Next.SAME_TRANSACTION;
        }

        /** ERROR-OUT: the message, then a cleared screen and COMMAREA for the next task. */
        private Next fail(CommArea area, String message) {
            screen.set(Item.ERROR, message);
            terminal.send(screen);
            screen.initialise();
            area.initialise();
            return Next.SAME_TRANSACTION;
        }

        private static String fit(String value, int width) {
            return value.length() >= width ? value.substring(0, width) : value + " ".repeat(width - value.length());
        }
    }

    /** The CICS side of the ports. */
    private final class Cics implements LifePolicyMenu.Terminal, LifePolicyMenu.Programs, LifePolicyMenu.Numbers {
        private final CicsTask task;

        private Cics(CicsTask task) {
            this.task = task;
        }

        @Override
        public void show(LifePolicyMenu.Screen screen) {
            sendMap(screen, true, "ERASE");
        }

        @Override
        public void send(LifePolicyMenu.Screen screen) {
            sendMap(screen, true);
        }

        @Override
        public void sendWithCursor(LifePolicyMenu.Screen screen) {
            sendMap(screen, true, "CURSOR");
        }

        @Override
        public void sendEmptyMap(LifePolicyMenu.Screen screen) {
            sendMap(screen, false, "MAPONLY");
        }

        private void sendMap(LifePolicyMenu.Screen screen, boolean withData, String... options) {
            Map<String, String> values = new LinkedHashMap<>();
            CicsTask.MapSubfields subfields = new CicsTask.MapSubfields();
            for (LifePolicyMenu.Item item : LifePolicyMenu.Item.values()) {
                values.put(item.field, screen.get(item));
                if (screen.cursorOn(item)) {
                    subfields.cursor(item.field);
                }
                char attribute = screen.attribute(item);
                subfields.attr(item.field, attribute == ' ' ? 0x40 : attribute);
            }
            int[] planned = task.planned("SEND-MAP", "SSMAPP2");
            if (planned[0] == 0) {
                task.sendMap("SSMAPP2", "SSMAP", withData ? Ssmapp2Screen.fromValues(values) : null, subfields,
                        options);
            }
            check(planned[0]);
        }

        /**
         * RECEIVE MAP under HANDLE AID CLEAR / PF3 and HANDLE CONDITION MAPFAIL: the typed fields go into the
         * symbolic map, BMS justifying the numeric ones.
         */
        @Override
        public LifePolicyMenu.Input receive(LifePolicyMenu.Screen screen) {
            int[] planned = task.planned("RECEIVE-MAP", "SSMAPP2");
            Optional<Ssmapp2Screen> received = planned[0] != 0 ? Optional.empty()
                    : task.receive("SSMAPP2", "SSMAP", Ssmapp2Screen.class);
            int response = planned[0] != 0 ? planned[0] : received.isPresent() ? 0 : DetCics.resp("MAPFAIL");
            if (received.isPresent()) {
                screen.clearForInput();
                response = task.mapInputResp();
                Map<String, String> typed = received.get().screenValues();
                for (LifePolicyMenu.Item item : LifePolicyMenu.Item.values()) {
                    if (typed.get(item.field) != null) {
                        place(screen, item, typed.get(item.field));
                    }
                }
            }
            String key = task.aid();
            boolean clear = "CLEAR".equals(key);
            boolean pf3 = "PF3".equals(key);
            if ((clear || pf3) && response != 0) {
                throw new IllegalStateException("HANDLE AID " + key + " and condition " + DetCics.condition(response)
                        + " on one input command: which CICS takes first is not documented");
            }
            if (response != 0 && "MAPFAIL".equals(DetCics.condition(response))) {
                return LifePolicyMenu.Input.END;
            }
            check(response);
            if (clear) {
                return LifePolicyMenu.Input.CLEAR;
            }
            return pf3 ? LifePolicyMenu.Input.END : LifePolicyMenu.Input.RECEIVED;
        }

        private void place(LifePolicyMenu.Screen screen, LifePolicyMenu.Item item, String typed) {
            Field field = Field.alphanumeric(new Storage(item.width), 0, item.width, false);
            Field length = Field.binary(new Storage(2), 0, 4, 0, true, false);
            if (item.numeric) {
                DetJustify.place(field, length, typed, CS, "RIGHT,ZERO");
            } else {
                DetCics.typed(field, length, typed, CS);
            }
            screen.received(item, Cobol.text(field, CS), Cobol.num(length, CS).intValue());
        }

        @Override
        public void sendText(String text) {
            int[] planned = task.planned("SEND-TEXT", "-");
            if (planned[0] == 0) {
                task.sendText(text, 24, "ERASE", "FREEKB");
            }
            check(planned[0]);
        }

        @Override
        public void link(String program, LifePolicyMenu.CommArea area) {
            byte[] bytes = Arrays.copyOf(area.bytes, AREA);
            Object request = request(program, bytes);
            String response = task.link(program, request, AREA, bytes);
            if ("NORMAL".equals(response)) {
                if (!task.linkAreaBack()) {
                    write(request, bytes);
                }
                System.arraycopy(bytes, 0, area.bytes, 0, AREA);
            }
            if (task.ended()) {
                throw ended();
            }
            check(DetCics.resp(response));
        }

        @Override
        public void rollback() {
            int[] planned = task.planned("ROLLBACK", "-");
            if (planned[0] == 0) {
                task.rollback();
            }
            check(planned[0]);
        }

        @Override
        public void toNumber(LifePolicyMenu.CommArea area, LifePolicyMenu.Ca item, String value) {
            byte[] from = value.getBytes(CS);
            Storage to = new Storage(item.length);
            Cobol.move(Field.alphanumeric(Storage.of(from), 0, from.length, false),
                    Field.zoned(to, 0, item.length, 0, false, false, false), CS);
            System.arraycopy(to.bytes, 0, area.bytes, item.at, item.length);
        }

        @Override
        public String text(LifePolicyMenu.CommArea area, LifePolicyMenu.Ca item, int width) {
            Field to = Field.alphanumeric(new Storage(width), 0, width, false);
            Cobol.move(number(area, item), to, CS);
            return Cobol.text(to, CS);
        }

        @Override
        public boolean positive(LifePolicyMenu.CommArea area, LifePolicyMenu.Ca item) {
            return Cobol.num(number(area, item), CS).signum() > 0;
        }

        @Override
        public int value(LifePolicyMenu.CommArea area, LifePolicyMenu.Ca item) {
            return Cobol.num(number(area, item), CS).intValue();
        }

        private Field number(LifePolicyMenu.CommArea area, LifePolicyMenu.Ca item) {
            return Field.zoned(Storage.of(area.bytes), item.at, item.length, 0, false, false, false);
        }

        /** A condition no HANDLE takes: CICS's default action (an abend, unless it is one to ignore). */
        private void check(int response) {
            if (response != 0) {
                DetCics.resolveCondition(Map.of(), task, DetCics.condition(response), Map.of(), this::ended);
            }
        }

        private TaskEnded ended() {
            return DetCics.abended(task, () -> { }, TaskEnded::new);
        }
    }

    /** The linked program's request object, read from the COMMAREA's first four items. */
    private static Object request(String program, byte[] area) {
        switch (program) {
            case "LGIPOL01": {
                Lgipol01Dfhcommarea d = new Lgipol01Dfhcommarea();
                read(area, d::setCaRequestId, d::setCaReturnCode, d::setCaCustomerNum, d::setCaRequestSpecific);
                return d;
            }
            case "LGAPOL01": {
                Lgapol01Dfhcommarea d = new Lgapol01Dfhcommarea();
                read(area, d::setCaRequestId, d::setCaReturnCode, d::setCaCustomerNum, d::setCaRequestSpecific);
                return d;
            }
            case "LGDPOL01": {
                Lgdpol01Dfhcommarea d = new Lgdpol01Dfhcommarea();
                read(area, d::setCaRequestId, d::setCaReturnCode, d::setCaCustomerNum, d::setCaRequestSpecific);
                return d;
            }
            default: {
                Lgupol01Dfhcommarea d = new Lgupol01Dfhcommarea();
                read(area, d::setCaRequestId, d::setCaReturnCode, d::setCaCustomerNum, d::setCaRequestSpecific);
                return d;
            }
        }
    }

    /** The request object written back over the COMMAREA, when the linked program answered through it. */
    private static void write(Object request, byte[] area) {
        if (request instanceof Lgipol01Dfhcommarea d) {
            write(area, d.getCaRequestId(), d.getCaReturnCode(), d.getCaCustomerNum(), d.getCaRequestSpecific());
        } else if (request instanceof Lgapol01Dfhcommarea d) {
            write(area, d.getCaRequestId(), d.getCaReturnCode(), d.getCaCustomerNum(), d.getCaRequestSpecific());
        } else if (request instanceof Lgdpol01Dfhcommarea d) {
            write(area, d.getCaRequestId(), d.getCaReturnCode(), d.getCaCustomerNum(), d.getCaRequestSpecific());
        } else if (request instanceof Lgupol01Dfhcommarea d) {
            write(area, d.getCaRequestId(), d.getCaReturnCode(), d.getCaCustomerNum(), d.getCaRequestSpecific());
        }
    }

    private static void read(byte[] area, Consumer<String> requestId, Consumer<Integer> returnCode,
            Consumer<Long> customerNum, Consumer<String> specific) {
        Storage s = Storage.of(area);
        requestId.accept(Cobol.text(Field.alphanumeric(s, 0, 6, false), CS));
        returnCode.accept(Cobol.num(Field.zoned(s, 6, 2, 0, false, false, false), CS).intValue());
        customerNum.accept(Cobol.num(Field.zoned(s, 8, 10, 0, false, false, false), CS).longValue());
        specific.accept(Cobol.text(Field.alphanumeric(s, 18, AREA - 18, false), CS));
    }

    private static void write(byte[] area, String requestId, Integer returnCode, Long customerNum, String specific) {
        Storage s = Storage.of(area);
        Cobol.move(requestId == null ? "" : requestId, Field.alphanumeric(s, 0, 6, false), CS);
        Cobol.move(java.math.BigDecimal.valueOf(returnCode == null ? 0 : returnCode),
                Field.zoned(s, 6, 2, 0, false, false, false), CS);
        Cobol.move(java.math.BigDecimal.valueOf(customerNum == null ? 0 : customerNum),
                Field.zoned(s, 8, 10, 0, false, false, false), CS);
        Cobol.move(specific == null ? "" : specific, Field.alphanumeric(s, 18, AREA - 18, false), CS);
        System.arraycopy(s.bytes, 0, area, 0, AREA);  // Storage.of holds a copy
    }

    public void runTask(CicsTask task) {
        boolean truncBefore = Cobol.swapTruncBinary(true);  // TRUNC(STD)
        boolean pfdBefore = Cobol.swapNumprocPfd(false);  // NUMPROC(NOPFD)
        try {
            Cics cics = new Cics(task);
            LifePolicyMenu.CommArea area = new LifePolicyMenu.CommArea(AREA, CS);
            int passed = 0;
            if (task.hasCommarea()) {
                passed = DetCics.eibCalen(task, AREA);
            } else if (task.linkArea() != null) {
                passed = DetCics.eibCalen(task, task.linkArea().length);
            }
            try {
                LifePolicyMenu.Next next = new LifePolicyMenu(cics, cics, cics).run(passed > 0, area);
                if (next == LifePolicyMenu.Next.SAME_TRANSACTION) {
                    returnToMenu(task, area);
                } else {
                    task.returnTransid(null, null);
                }
            } catch (TaskEnded ended) {
                // an abend ended the task
            }
        } finally {
            Cobol.swapTruncBinary(truncBefore);
            Cobol.swapNumprocPfd(pfdBefore);
        }
    }

    private static void returnToMenu(CicsTask task, LifePolicyMenu.CommArea area) {
        Lgtestp2CommArea next = new Lgtestp2CommArea();
        read(area.bytes, next::setCaRequestId, next::setCaReturnCode, next::setCaCustomerNum,
                next::setCaRequestSpecific);
        task.returnTransid(TRANSID, next, (Integer) null, Arrays.copyOf(area.bytes, AREA));
    }

    /** The task ended (an abend): unwinds the program. */
    private static final class TaskEnded extends RuntimeException {
        private static final long serialVersionUID = 1L;
    }

    public Lgtestp2CommArea handleTransaction(String transid, Lgtestp2CommArea request) {
        CicsTask.Region region = cicsTasks.region();
        CicsTask task = region.transaction(transid, request);
        region.run(task, PROGRAM, this::runTask);
        return task.returned(Lgtestp2CommArea.class);
    }

    public Lgtestp2CommArea handleTransaction(String transid, Lgtestp2CommArea request, byte[] area) {
        CicsTask.Region region = cicsTasks.region();
        CicsTask task = region.transaction(transid, request, area);
        region.run(task, PROGRAM, this::runTask);
        lastAnswerBytes = task.returnedBytes();
        return task.returned(Lgtestp2CommArea.class);
    }

    /** The bytes the last byte-carrying handleTransaction's RETURN passed on (a copy; null: none). */
    public byte[] lastAnswerBytes() {
        return DetCics.copyBytes(lastAnswerBytes);
    }
}
