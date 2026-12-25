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
import com.gitgalaxy.modernized.dto.contract.Lgtestp4CommArea;
import com.gitgalaxy.modernized.dto.screen.Ssmapp4Screen;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Optional;
import java.util.function.Consumer;
import org.springframework.stereotype.Service;

/**
 * LGTESTP4 (lgtestp4.cbl): the commercial policy menu, transaction SSP4.
 *
 * <p>The menu's rules are {@link CommercialPolicyMenu}: which option links which program with which values, and what
 * the screen then says. It holds the screen and the COMMAREA, and reaches the terminal and the other programs
 * only through its ports.
 */
@Service
public class Lgtestp4Service {

    private static final String PROGRAM = "LGTESTP4";
    private static final String TRANSID = "SSP4";
    private static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final int AREA = 32500;

    private final CicsTaskFactory cicsTasks;
    private byte[] lastAnswerBytes;

    public Lgtestp4Service(CicsTaskFactory cicsTasks) {
        this.cicsTasks = cicsTasks;
    }

    /** The menu program: one task answers one screen, or shows the first one. */
    static final class CommercialPolicyMenu {

        /** The map's named fields, in screen order; a numeric field is right-justified with zeros on input. */
        enum Item {
            PNO("ENP4PNO", 10, true),
            CNO("ENP4CNO", 10, true),
            IDA("ENP4IDA", 10, false),
            EDA("ENP4EDA", 10, false),
            ADD("ENP4ADD", 25, false),
            HPC("ENP4HPC", 8, false),
            LAT("ENP4LAT", 11, true),
            LON("ENP4LON", 11, true),
            CUS("ENP4CUS", 25, false),
            PTY("ENP4PTY", 25, false),
            FPE("ENP4FPE", 4, true),
            FPR("ENP4FPR", 8, true),
            CPE("ENP4CPE", 4, true),
            CPR("ENP4CPR", 8, true),
            XPE("ENP4XPE", 4, true),
            XPR("ENP4XPR", 8, true),
            WPE("ENP4WPE", 4, true),
            WPR("ENP4WPR", 8, true),
            STA("ENP4STA", 4, true),
            REJ("ENP4REJ", 25, true),
            OPT("ENP4OPT", 1, true),
            ERROR("ERP4FLD", 40, false);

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
         * The symbolic map: SSMAPP4I and SSMAPP4O share their storage, so what a RECEIVE leaves in a field is
         * what the next SEND carries. Each field has its data, its length (-1: the cursor) and its attribute byte.
         */
        static final class Screen {
            private final String[] data = new String[Item.values().length];
            private final int[] length = new int[Item.values().length];
            private final char[] attribute = new char[Item.values().length];

            Screen() {
                clearForInput();
            }

            /** INITIALIZE SSMAPP4I: spaces, no lengths, blank attributes. */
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

        /** The COMMAREA items the menu reads or writes (lgcmarea.cpy, the commercial policy layout). */
        enum Ca {
            REQUEST_ID(0, 6), RETURN_CODE(6, 2), CUSTOMER_NUM(8, 10), POLICY_NUM(18, 10), ISSUE_DATE(28, 10),
            EXPIRY_DATE(38, 10), ADDRESS(100, 255), POSTCODE(355, 8), LATITUDE(363, 11), LONGITUDE(374, 11),
            CUSTOMER(385, 255), PROPERTY_TYPE(640, 255), FIRE_PERIL(895, 4), FIRE_PREMIUM(899, 8),
            CRIME_PERIL(907, 4), CRIME_PREMIUM(911, 8), FLOOD_PERIL(919, 4), FLOOD_PREMIUM(923, 8),
            WEATHER_PERIL(931, 4), WEATHER_PREMIUM(935, 8), STATUS(943, 4), REJECT_REASON(947, 255);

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

        CommercialPolicyMenu(Terminal terminal, Programs programs, Numbers numbers) {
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
            for (Item item : new Item[] {Item.FPE, Item.FPR, Item.CPE, Item.CPR, Item.XPE, Item.XPR, Item.WPE,
                    Item.WPR, Item.STA}) {
                screen.set(item, "\0".repeat(item.width));
            }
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

        /** The inquiry's key: both numbers, the policy, the customer, else the postcode (else no request id). */
        private Next inquire(CommArea area) {
            boolean customer = keyed(Item.CNO, "0000000000");
            boolean policy = keyed(Item.PNO, "0000000000");
            if (customer && policy) {
                area.set(Ca.REQUEST_ID, "01ICOM");
                selectPolicy(area);
            } else if (policy) {
                area.set(Ca.REQUEST_ID, "02ICOM");
                numbers.toNumber(area, Ca.POLICY_NUM, screen.get(Item.PNO));
            } else if (customer) {
                area.set(Ca.REQUEST_ID, "03ICOM");
                numbers.toNumber(area, Ca.CUSTOMER_NUM, screen.get(Item.CNO));
            } else if (keyed(Item.HPC, "00000000")) {
                area.set(Ca.REQUEST_ID, "05ICOM");
                area.set(Ca.POSTCODE, screen.get(Item.HPC));
            }
            programs.link("LGIPOL01", area);
            if (numbers.positive(area, Ca.RETURN_CODE)) {
                return fail(area, "No data was returned.");
            }
            screen.set(Item.PNO, numbers.text(area, Ca.POLICY_NUM, Item.PNO.width));
            screen.set(Item.CNO, numbers.text(area, Ca.CUSTOMER_NUM, Item.CNO.width));
            showPolicy(area);
            terminal.send(screen);
            return Next.SAME_TRANSACTION;
        }

        /** Not spaces, not LOW-VALUES, not the literal 0 (one character, space filled), not the zeros. */
        private boolean keyed(Item item, String zeros) {
            String value = screen.get(item);
            return !value.equals(" ".repeat(item.width)) && !value.equals("\0".repeat(item.width))
                    && !value.equals("0" + " ".repeat(item.width - 1)) && !value.equals(zeros);
        }

        private Next add(CommArea area) {
            area.set(Ca.REQUEST_ID, "01ACOM");
            readPolicy(area);
            programs.link("LGAPOL01", area);
            if (numbers.positive(area, Ca.RETURN_CODE)) {
                programs.rollback();
                return fail(area, numbers.value(area, Ca.RETURN_CODE) == 70
                        ? "Customer does not exist" : "Error Adding Commercial Policy");
            }
            return confirm(area, "New Commercial Policy Inserted");
        }

        private Next delete(CommArea area) {
            area.set(Ca.REQUEST_ID, "01DCOM");
            selectPolicy(area);
            programs.link("LGDPOL01", area);
            if (numbers.positive(area, Ca.RETURN_CODE)) {
                programs.rollback();
                return fail(area, "Error Deleting Commercial Policy");
            }
            for (Item item : new Item[] {Item.EDA, Item.ADD, Item.HPC, Item.LAT, Item.LON, Item.CUS, Item.PTY,
                    Item.FPE, Item.FPR, Item.CPE, Item.CPR, Item.XPE, Item.XPR, Item.WPE, Item.WPR, Item.STA, Item.REJ}) {
                screen.set(item, "");
            }
            screen.set(Item.OPT, " ");
            screen.set(Item.ERROR, "Commercial Policy Deleted");
            terminal.send(screen);
            return Next.SAME_TRANSACTION;
        }

        private void selectPolicy(CommArea area) {
            numbers.toNumber(area, Ca.CUSTOMER_NUM, screen.get(Item.CNO));
            numbers.toNumber(area, Ca.POLICY_NUM, screen.get(Item.PNO));
        }

        /** The new policy's values from the screen. */
        private void readPolicy(CommArea area) {
            numbers.toNumber(area, Ca.CUSTOMER_NUM, screen.get(Item.CNO));
            area.set(Ca.ISSUE_DATE, screen.get(Item.IDA));
            area.set(Ca.EXPIRY_DATE, screen.get(Item.EDA));
            area.set(Ca.ADDRESS, screen.get(Item.ADD));
            area.set(Ca.POSTCODE, screen.get(Item.HPC));
            area.set(Ca.LATITUDE, screen.get(Item.LAT));
            area.set(Ca.LONGITUDE, screen.get(Item.LON));
            area.set(Ca.CUSTOMER, screen.get(Item.CUS));
            area.set(Ca.PROPERTY_TYPE, screen.get(Item.PTY));
            numbers.toNumber(area, Ca.FIRE_PERIL, screen.get(Item.FPE));
            numbers.toNumber(area, Ca.FIRE_PREMIUM, screen.get(Item.FPR));
            numbers.toNumber(area, Ca.CRIME_PERIL, screen.get(Item.CPE));
            numbers.toNumber(area, Ca.CRIME_PREMIUM, screen.get(Item.CPR));
            numbers.toNumber(area, Ca.FLOOD_PERIL, screen.get(Item.XPE));
            numbers.toNumber(area, Ca.FLOOD_PREMIUM, screen.get(Item.XPR));
            numbers.toNumber(area, Ca.WEATHER_PERIL, screen.get(Item.WPE));
            numbers.toNumber(area, Ca.WEATHER_PREMIUM, screen.get(Item.WPR));
            numbers.toNumber(area, Ca.STATUS, screen.get(Item.STA));
            area.set(Ca.REJECT_REASON, screen.get(Item.REJ));
        }

        private void showPolicy(CommArea area) {
            screen.set(Item.IDA, area.get(Ca.ISSUE_DATE));
            screen.set(Item.EDA, area.get(Ca.EXPIRY_DATE));
            screen.set(Item.ADD, area.get(Ca.ADDRESS));
            screen.set(Item.HPC, area.get(Ca.POSTCODE));
            screen.set(Item.LAT, area.get(Ca.LATITUDE));
            screen.set(Item.LON, area.get(Ca.LONGITUDE));
            screen.set(Item.CUS, area.get(Ca.CUSTOMER));
            screen.set(Item.PTY, area.get(Ca.PROPERTY_TYPE));
            screen.set(Item.FPE, numbers.text(area, Ca.FIRE_PERIL, Item.FPE.width));
            screen.set(Item.FPR, numbers.text(area, Ca.FIRE_PREMIUM, Item.FPR.width));
            screen.set(Item.CPE, numbers.text(area, Ca.CRIME_PERIL, Item.CPE.width));
            screen.set(Item.CPR, numbers.text(area, Ca.CRIME_PREMIUM, Item.CPR.width));
            screen.set(Item.XPE, numbers.text(area, Ca.FLOOD_PERIL, Item.XPE.width));
            screen.set(Item.XPR, numbers.text(area, Ca.FLOOD_PREMIUM, Item.XPR.width));
            screen.set(Item.WPE, numbers.text(area, Ca.WEATHER_PERIL, Item.WPE.width));
            screen.set(Item.WPR, numbers.text(area, Ca.WEATHER_PREMIUM, Item.WPR.width));
            screen.set(Item.STA, numbers.text(area, Ca.STATUS, Item.STA.width));
            screen.set(Item.REJ, area.get(Ca.REJECT_REASON));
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
    private final class Cics implements CommercialPolicyMenu.Terminal, CommercialPolicyMenu.Programs, CommercialPolicyMenu.Numbers {
        private final CicsTask task;

        private Cics(CicsTask task) {
            this.task = task;
        }

        @Override
        public void show(CommercialPolicyMenu.Screen screen) {
            sendMap(screen, true, "ERASE");
        }

        @Override
        public void send(CommercialPolicyMenu.Screen screen) {
            sendMap(screen, true);
        }

        @Override
        public void sendWithCursor(CommercialPolicyMenu.Screen screen) {
            sendMap(screen, true, "CURSOR");
        }

        @Override
        public void sendEmptyMap(CommercialPolicyMenu.Screen screen) {
            sendMap(screen, false, "MAPONLY");
        }

        private void sendMap(CommercialPolicyMenu.Screen screen, boolean withData, String... options) {
            Map<String, String> values = new LinkedHashMap<>();
            CicsTask.MapSubfields subfields = new CicsTask.MapSubfields();
            for (CommercialPolicyMenu.Item item : CommercialPolicyMenu.Item.values()) {
                values.put(item.field, screen.get(item));
                if (screen.cursorOn(item)) {
                    subfields.cursor(item.field);
                }
                char attribute = screen.attribute(item);
                subfields.attr(item.field, attribute == ' ' ? 0x40 : attribute);
            }
            int[] planned = task.planned("SEND-MAP", "SSMAPP4");
            if (planned[0] == 0) {
                task.sendMap("SSMAPP4", "SSMAP", withData ? Ssmapp4Screen.fromValues(values) : null, subfields,
                        options);
            }
            check(planned[0]);
        }

        /**
         * RECEIVE MAP under HANDLE AID CLEAR / PF3 and HANDLE CONDITION MAPFAIL: the typed fields go into the
         * symbolic map, BMS justifying the numeric ones.
         */
        @Override
        public CommercialPolicyMenu.Input receive(CommercialPolicyMenu.Screen screen) {
            int[] planned = task.planned("RECEIVE-MAP", "SSMAPP4");
            Optional<Ssmapp4Screen> received = planned[0] != 0 ? Optional.empty()
                    : task.receive("SSMAPP4", "SSMAP", Ssmapp4Screen.class);
            int response = planned[0] != 0 ? planned[0] : received.isPresent() ? 0 : DetCics.resp("MAPFAIL");
            if (received.isPresent()) {
                screen.clearForInput();
                response = task.mapInputResp();
                Map<String, String> typed = received.get().screenValues();
                for (CommercialPolicyMenu.Item item : CommercialPolicyMenu.Item.values()) {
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
                return CommercialPolicyMenu.Input.END;
            }
            check(response);
            if (clear) {
                return CommercialPolicyMenu.Input.CLEAR;
            }
            return pf3 ? CommercialPolicyMenu.Input.END : CommercialPolicyMenu.Input.RECEIVED;
        }

        private void place(CommercialPolicyMenu.Screen screen, CommercialPolicyMenu.Item item, String typed) {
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
        public void link(String program, CommercialPolicyMenu.CommArea area) {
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
        public void toNumber(CommercialPolicyMenu.CommArea area, CommercialPolicyMenu.Ca item, String value) {
            byte[] from = value.getBytes(CS);
            Storage to = new Storage(item.length);
            Cobol.move(Field.alphanumeric(Storage.of(from), 0, from.length, false),
                    Field.zoned(to, 0, item.length, 0, false, false, false), CS);
            System.arraycopy(to.bytes, 0, area.bytes, item.at, item.length);
        }

        @Override
        public String text(CommercialPolicyMenu.CommArea area, CommercialPolicyMenu.Ca item, int width) {
            Field to = Field.alphanumeric(new Storage(width), 0, width, false);
            Cobol.move(number(area, item), to, CS);
            return Cobol.text(to, CS);
        }

        @Override
        public boolean positive(CommercialPolicyMenu.CommArea area, CommercialPolicyMenu.Ca item) {
            return Cobol.num(number(area, item), CS).signum() > 0;
        }

        @Override
        public int value(CommercialPolicyMenu.CommArea area, CommercialPolicyMenu.Ca item) {
            return Cobol.num(number(area, item), CS).intValue();
        }

        private Field number(CommercialPolicyMenu.CommArea area, CommercialPolicyMenu.Ca item) {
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
            default:
                throw new IllegalStateException(program);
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
            CommercialPolicyMenu.CommArea area = new CommercialPolicyMenu.CommArea(AREA, CS);
            int passed = 0;
            if (task.hasCommarea()) {
                passed = DetCics.eibCalen(task, AREA);
            } else if (task.linkArea() != null) {
                passed = DetCics.eibCalen(task, task.linkArea().length);
            }
            try {
                CommercialPolicyMenu.Next next = new CommercialPolicyMenu(cics, cics, cics).run(passed > 0, area);
                if (next == CommercialPolicyMenu.Next.SAME_TRANSACTION) {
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

    private static void returnToMenu(CicsTask task, CommercialPolicyMenu.CommArea area) {
        Lgtestp4CommArea next = new Lgtestp4CommArea();
        read(area.bytes, next::setCaRequestId, next::setCaReturnCode, next::setCaCustomerNum,
                next::setCaRequestSpecific);
        task.returnTransid(TRANSID, next, (Integer) null, Arrays.copyOf(area.bytes, AREA));
    }

    /** The task ended (an abend): unwinds the program. */
    private static final class TaskEnded extends RuntimeException {
        private static final long serialVersionUID = 1L;
    }

    public Lgtestp4CommArea handleTransaction(String transid, Lgtestp4CommArea request) {
        CicsTask.Region region = cicsTasks.region();
        CicsTask task = region.transaction(transid, request);
        region.run(task, PROGRAM, this::runTask);
        return task.returned(Lgtestp4CommArea.class);
    }

    public Lgtestp4CommArea handleTransaction(String transid, Lgtestp4CommArea request, byte[] area) {
        CicsTask.Region region = cicsTasks.region();
        CicsTask task = region.transaction(transid, request, area);
        region.run(task, PROGRAM, this::runTask);
        lastAnswerBytes = task.returnedBytes();
        return task.returned(Lgtestp4CommArea.class);
    }

    /** The bytes the last byte-carrying handleTransaction's RETURN passed on (a copy; null: none). */
    public byte[] lastAnswerBytes() {
        return DetCics.copyBytes(lastAnswerBytes);
    }
}
