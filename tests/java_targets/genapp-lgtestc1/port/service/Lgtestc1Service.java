package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.cobolrt.cics.DetJustify;
import com.gitgalaxy.modernized.dto.contract.Lgacus01Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgicus01Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgtestc1CommArea;
import com.gitgalaxy.modernized.dto.contract.Lgucus01Dfhcommarea;
import com.gitgalaxy.modernized.dto.screen.Ssmapc1Screen;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.function.Consumer;
import org.springframework.stereotype.Service;

/**
 * LGTESTC1 (lgtestc1.cbl): the customer menu, transaction SSC1.
 *
 * <p>The menu's rules are {@link CustomerMenu}: which option links which program with which values, and what
 * the screen then says. It holds the screen and the COMMAREA, and reaches the terminal and the other programs
 * only through its ports.
 */
@Service
public class Lgtestc1Service {

    private static final String PROGRAM = "LGTESTC1";
    private static final String TRANSID = "SSC1";
    private static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final int AREA = 32500;
    private static final String QUEUE = "GENACNTL";
    private static final int RECORD = 80;  // READ-MSG
    private static final Charset REGION = DetCics.region("IBM037");  // the queue's bytes in the region

    private final CicsTaskFactory cicsTasks;
    private byte[] lastAnswerBytes;

    public Lgtestc1Service(CicsTaskFactory cicsTasks) {
        this.cicsTasks = cicsTasks;
    }

    /** The menu program: one task answers one screen, or shows the first one. */
    static final class CustomerMenu {

        /** The map's named fields, in screen order, with the JUSTIFY that BMS applies on input (null: none). */
        enum Item {
            CNO("ENT1CNO", 10, "RIGHT,ZERO"), FNA("ENT1FNA", 10, null), LNA("ENT1LNA", 20, null),
            DOB("ENT1DOB", 10, null), HNM("ENT1HNM", 20, null), HNO("ENT1HNO", 4, null),
            HPC("ENT1HPC", 8, null), HP1("ENT1HP1", 20, null), HP2("ENT1HP2", 20, "BLANK"),
            HMO("ENT1HMO", 27, "BLANK"), OPT("ENT1OPT", 1, "RIGHT,ZERO"), ERROR("ERRFLD", 40, null);

            final String field;
            final int width;
            final String justify;

            Item(String field, int width, String justify) {
                this.field = field;
                this.width = width;
                this.justify = justify;
            }
        }

        /**
         * The symbolic map: SSMAPC1I and SSMAPC1O share their storage, so what a RECEIVE leaves in a field is
         * what the next SEND carries. Each field has its data, its length (-1: the cursor) and its attribute byte.
         */
        static final class Screen {
            private final String[] data = new String[Item.values().length];
            private final int[] length = new int[Item.values().length];
            private final char[] attribute = new char[Item.values().length];

            Screen() {
                clearForInput();
            }

            /** INITIALIZE SSMAPC1I: spaces, no lengths, blank attributes. */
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

            void replaceAll(byte from, byte to) {
                for (int i = 0; i < bytes.length; i++) {
                    if (bytes[i] == from) {
                        bytes[i] = to;
                    }
                }
            }
        }

        /** The COMMAREA items the menu reads or writes (lgcmarea.cpy, the customer layout). */
        enum Ca {
            REQUEST_ID(0, 6), RETURN_CODE(6, 2), CUSTOMER_NUM(8, 10), FIRST_NAME(18, 10), LAST_NAME(28, 20),
            DOB(48, 10), HOUSE_NAME(58, 20), HOUSE_NUMBER(78, 4), POSTCODE(82, 8), PHONE_MOBILE(93, 20),
            PHONE_HOME(113, 20), EMAIL(133, 100);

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

        /** The GENACNTL temporary storage queue: the region's note of its lowest and highest customer number. */
        interface ControlQueue {
            void enqueue();

            /** READQ TS ITEM(1). */
            Read readFirst();

            Read readNext();

            /** WRITEQ TS ... REWRITE ITEM(item). */
            void rewrite(int item, String record);

            void append(String record);

            void dequeue();
        }

        /** A READQ: its RESP (0: NORMAL) and the item read (null: nothing was). */
        record Read(int response, String item) {
        }

        /** How the task ends: RETURN TRANSID with the COMMAREA, or a plain RETURN. */
        enum Next { SAME_TRANSACTION, END }

        private final Terminal terminal;
        private final Programs programs;
        private final Numbers numbers;
        private final ControlQueue queue;
        private final Screen screen = new Screen();

        CustomerMenu(Terminal terminal, Programs programs, Numbers numbers, ControlQueue queue) {
            this.terminal = terminal;
            this.programs = programs;
            this.numbers = numbers;
            this.queue = queue;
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
            if (!fetchCustomer(area)) {
                return fail(area, "No data was returned.");
            }
            showCustomer(area);
            terminal.send(screen);
            return Next.SAME_TRANSACTION;
        }

        /** A new customer; one that could not be added is rolled back, one that was is noted in GENACNTL. */
        private Next add(CommArea area) {
            area.set(Ca.REQUEST_ID, "01ACUS");
            numbers.toNumber(area, Ca.CUSTOMER_NUM, "0");
            readCustomer(area);
            programs.link("LGACUS01", area);
            if (numbers.positive(area, Ca.RETURN_CODE)) {
                programs.rollback();
                return fail(area, "Error Adding Customer");
            }
            noteCustomer(area);
            return confirm(area, "New Customer Inserted");
        }

        /** Shows the customer, receives the changes and sends them on; a failed update is not rolled back. */
        private Next update(CommArea area) {
            if (!fetchCustomer(area)) {
                return fail(area, "No data was returned.");
            }
            showCustomer(area);
            terminal.send(screen);
            Input input = terminal.receive(screen);
            if (input != Input.RECEIVED) {
                return leave(input);
            }
            area.set(Ca.REQUEST_ID, "01UCUS");
            numbers.toNumber(area, Ca.CUSTOMER_NUM, screen.get(Item.CNO));
            readCustomer(area);
            programs.link("LGUCUS01", area);
            if (numbers.positive(area, Ca.RETURN_CODE)) {
                return fail(area, "Error Updating Customer");
            }
            return confirm(area, "Customer details updated");
        }

        private boolean fetchCustomer(CommArea area) {
            area.set(Ca.REQUEST_ID, "01ICUS");
            numbers.toNumber(area, Ca.CUSTOMER_NUM, screen.get(Item.CNO));
            programs.link("LGICUS01", area);
            return !numbers.positive(area, Ca.RETURN_CODE);
        }

        /** The customer's details from the screen: no X'00' left in the COMMAREA, the postcode in capitals. */
        private void readCustomer(CommArea area) {
            area.set(Ca.FIRST_NAME, screen.get(Item.FNA));
            area.set(Ca.LAST_NAME, screen.get(Item.LNA));
            area.set(Ca.DOB, screen.get(Item.DOB));
            area.set(Ca.HOUSE_NAME, screen.get(Item.HNM));
            area.set(Ca.HOUSE_NUMBER, screen.get(Item.HNO));
            area.set(Ca.POSTCODE, screen.get(Item.HPC));
            area.set(Ca.PHONE_HOME, screen.get(Item.HP1));
            area.set(Ca.PHONE_MOBILE, screen.get(Item.HP2));
            area.set(Ca.EMAIL, screen.get(Item.HMO));
            // INSPECT ... REPLACING ALL X'00' BY X'40': the source's hex byte, a space in EBCDIC
            area.replaceAll((byte) 0x00, (byte) 0x40);
            area.set(Ca.POSTCODE, area.get(Ca.POSTCODE).toUpperCase(Locale.ROOT));
        }

        private void showCustomer(CommArea area) {
            screen.set(Item.FNA, area.get(Ca.FIRST_NAME));
            screen.set(Item.LNA, area.get(Ca.LAST_NAME));
            screen.set(Item.DOB, area.get(Ca.DOB));
            screen.set(Item.HNM, area.get(Ca.HOUSE_NAME));
            screen.set(Item.HNO, area.get(Ca.HOUSE_NUMBER));
            screen.set(Item.HPC, area.get(Ca.POSTCODE));
            screen.set(Item.HP1, area.get(Ca.PHONE_HOME));
            screen.set(Item.HP2, area.get(Ca.PHONE_MOBILE));
            screen.set(Item.HMO, area.get(Ca.EMAIL));
        }

        /**
         * WRITE-GENACNTL, one task at a time: rewrite the queue's HIGH CUSTOMER item, or, where no item after
         * the first is one (or there is no queue), write its three items.
         *
         * <p>As in the source, the LOW and HIGH records are written from the 13 and 14 byte labels with lengths
         * 23 and 24, so what follows the label is past the item: IBM leaves it undefined, the proof writes
         * spaces (register X6). The customer number moved beside the label is not what the length reaches there.
         */
        private void noteCustomer(CommArea area) {
            queue.enqueue();
            if (!rewriteHighest()) {
                queue.append(fit("**** GENAPP CNTL", 20));
                queue.append(fit("LOW CUSTOMER=", 23));
                queue.append(fit("HIGH CUSTOMER=", 24));
            }
            queue.dequeue();
        }

        private boolean rewriteHighest() {
            Read read = queue.readFirst();
            String message = overlay(fit("", 80), read.item());
            int item = 1;
            while (read.response() == 0) {
                read = queue.readNext();
                message = overlay(message, read.item());
                item++;
                if (read.response() == 0 && message.startsWith("HIGH CUSTOMER")) {
                    queue.rewrite(item, fit("HIGH CUSTOMER=", 24));
                    return true;
                }
            }
            return false;
        }

        /** READQ INTO: the item over the start of READ-MSG, the rest as it was. */
        private static String overlay(String message, String item) {
            if (item == null) {
                return message;
            }
            return item.length() >= message.length() ? item.substring(0, message.length())
                    : item + message.substring(item.length());
        }

        private Next confirm(CommArea area, String message) {
            screen.set(Item.CNO, numbers.text(area, Ca.CUSTOMER_NUM, Item.CNO.width));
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
    private final class Cics implements CustomerMenu.Terminal, CustomerMenu.Programs, CustomerMenu.Numbers,
            CustomerMenu.ControlQueue {
        private final CicsTask task;

        private Cics(CicsTask task) {
            this.task = task;
        }

        @Override
        public void show(CustomerMenu.Screen screen) {
            sendMap(screen, true, "ERASE");
        }

        @Override
        public void send(CustomerMenu.Screen screen) {
            sendMap(screen, true);
        }

        @Override
        public void sendWithCursor(CustomerMenu.Screen screen) {
            sendMap(screen, true, "CURSOR");
        }

        @Override
        public void sendEmptyMap(CustomerMenu.Screen screen) {
            sendMap(screen, false, "MAPONLY");
        }

        private void sendMap(CustomerMenu.Screen screen, boolean withData, String... options) {
            Map<String, String> values = new LinkedHashMap<>();
            CicsTask.MapSubfields subfields = new CicsTask.MapSubfields();
            for (CustomerMenu.Item item : CustomerMenu.Item.values()) {
                values.put(item.field, screen.get(item));
                if (screen.cursorOn(item)) {
                    subfields.cursor(item.field);
                }
                char attribute = screen.attribute(item);
                subfields.attr(item.field, attribute == ' ' ? 0x40 : attribute);
            }
            int[] planned = task.planned("SEND-MAP", "SSMAPC1");
            if (planned[0] == 0) {
                task.sendMap("SSMAPC1", "SSMAP", withData ? Ssmapc1Screen.fromValues(values) : null, subfields,
                        options);
            }
            check(planned[0]);
        }

        /**
         * RECEIVE MAP under HANDLE AID CLEAR / PF3 and HANDLE CONDITION MAPFAIL: the typed fields go into the
         * symbolic map, BMS justifying the numeric ones.
         */
        @Override
        public CustomerMenu.Input receive(CustomerMenu.Screen screen) {
            int[] planned = task.planned("RECEIVE-MAP", "SSMAPC1");
            Optional<Ssmapc1Screen> received = planned[0] != 0 ? Optional.empty()
                    : task.receive("SSMAPC1", "SSMAP", Ssmapc1Screen.class);
            int response = planned[0] != 0 ? planned[0] : received.isPresent() ? 0 : DetCics.resp("MAPFAIL");
            if (received.isPresent()) {
                screen.clearForInput();
                response = task.mapInputResp();
                Map<String, String> typed = received.get().screenValues();
                for (CustomerMenu.Item item : CustomerMenu.Item.values()) {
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
                return CustomerMenu.Input.END;
            }
            check(response);
            if (clear) {
                return CustomerMenu.Input.CLEAR;
            }
            return pf3 ? CustomerMenu.Input.END : CustomerMenu.Input.RECEIVED;
        }

        private void place(CustomerMenu.Screen screen, CustomerMenu.Item item, String typed) {
            Field field = Field.alphanumeric(new Storage(item.width), 0, item.width, false);
            Field length = Field.binary(new Storage(2), 0, 4, 0, true, false);
            if (item.justify != null) {
                DetJustify.place(field, length, typed, CS, item.justify);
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
        public void link(String program, CustomerMenu.CommArea area) {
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
        public void toNumber(CustomerMenu.CommArea area, CustomerMenu.Ca item, String value) {
            byte[] from = value.getBytes(CS);
            Storage to = new Storage(item.length);
            Cobol.move(Field.alphanumeric(Storage.of(from), 0, from.length, false),
                    Field.zoned(to, 0, item.length, 0, false, false, false), CS);
            System.arraycopy(to.bytes, 0, area.bytes, item.at, item.length);
        }

        @Override
        public String text(CustomerMenu.CommArea area, CustomerMenu.Ca item, int width) {
            Field to = Field.alphanumeric(new Storage(width), 0, width, false);
            Cobol.move(number(area, item), to, CS);
            return Cobol.text(to, CS);
        }

        @Override
        public boolean positive(CustomerMenu.CommArea area, CustomerMenu.Ca item) {
            return Cobol.num(number(area, item), CS).signum() > 0;
        }

        @Override
        public int value(CustomerMenu.CommArea area, CustomerMenu.Ca item) {
            return Cobol.num(number(area, item), CS).intValue();
        }

        private Field number(CustomerMenu.CommArea area, CustomerMenu.Ca item) {
            return Field.zoned(Storage.of(area.bytes), item.at, item.length, 0, false, false, false);
        }

        @Override
        public void enqueue() {
            check(task.enqChecked("STSQ-NAME", false, QUEUE.length(), null)[0]);
        }

        /** DEQ: the source gives no RESP and the queue was enqueued by this task. */
        @Override
        public void dequeue() {
        }

        @Override
        public CustomerMenu.Read readFirst() {
            return read(task.readqTs(QUEUE, 1, RECORD));
        }

        @Override
        public CustomerMenu.Read readNext() {
            return read(task.readqTsNext(QUEUE, RECORD));
        }

        private CustomerMenu.Read read(CicsTask.TsResult result) {
            String item = result.data() == null ? null : new String(DetCics.fromRegion(result.data(), REGION, CS), CS);
            return new CustomerMenu.Read(DetCics.resp(result.resp()), item);
        }

        /** Every WRITEQ has RESP, so a failed one is not an abend; the program does not look at it. */
        @Override
        public void rewrite(int item, String record) {
            task.rewriteqTs(QUEUE, item, DetCics.toRegion(record.getBytes(CS), CS, REGION));
        }

        @Override
        public void append(String record) {
            task.writeqTs(QUEUE, DetCics.toRegion(record.getBytes(CS), CS, REGION));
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
            case "LGICUS01": {
                Lgicus01Dfhcommarea d = new Lgicus01Dfhcommarea();
                read(area, d::setCaRequestId, d::setCaReturnCode, d::setCaCustomerNum, d::setCaRequestSpecific);
                return d;
            }
            case "LGACUS01": {
                Lgacus01Dfhcommarea d = new Lgacus01Dfhcommarea();
                read(area, d::setCaRequestId, d::setCaReturnCode, d::setCaCustomerNum, d::setCaRequestSpecific);
                return d;
            }
            default: {
                Lgucus01Dfhcommarea d = new Lgucus01Dfhcommarea();
                read(area, d::setCaRequestId, d::setCaReturnCode, d::setCaCustomerNum, d::setCaRequestSpecific);
                return d;
            }
        }
    }

    /** The request object written back over the COMMAREA, when the linked program answered through it. */
    private static void write(Object request, byte[] area) {
        if (request instanceof Lgicus01Dfhcommarea d) {
            write(area, d.getCaRequestId(), d.getCaReturnCode(), d.getCaCustomerNum(), d.getCaRequestSpecific());
        } else if (request instanceof Lgacus01Dfhcommarea d) {
            write(area, d.getCaRequestId(), d.getCaReturnCode(), d.getCaCustomerNum(), d.getCaRequestSpecific());
        } else if (request instanceof Lgucus01Dfhcommarea d) {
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
            CustomerMenu.CommArea area = new CustomerMenu.CommArea(AREA, CS);
            int passed = 0;
            if (task.hasCommarea()) {
                passed = DetCics.eibCalen(task, AREA);
            } else if (task.linkArea() != null) {
                passed = DetCics.eibCalen(task, task.linkArea().length);
            }
            try {
                CustomerMenu.Next next = new CustomerMenu(cics, cics, cics, cics).run(passed > 0, area);
                if (next == CustomerMenu.Next.SAME_TRANSACTION) {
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

    private static void returnToMenu(CicsTask task, CustomerMenu.CommArea area) {
        Lgtestc1CommArea next = new Lgtestc1CommArea();
        read(area.bytes, next::setCaRequestId, next::setCaReturnCode, next::setCaCustomerNum,
                next::setCaRequestSpecific);
        task.returnTransid(TRANSID, next, (Integer) null, Arrays.copyOf(area.bytes, AREA));
    }

    /** The task ended (an abend): unwinds the program. */
    private static final class TaskEnded extends RuntimeException {
        private static final long serialVersionUID = 1L;
    }

    public Lgtestc1CommArea handleTransaction(String transid, Lgtestc1CommArea request) {
        CicsTask.Region region = cicsTasks.region();
        CicsTask task = region.transaction(transid, request);
        region.run(task, PROGRAM, this::runTask);
        return task.returned(Lgtestc1CommArea.class);
    }

    public Lgtestc1CommArea handleTransaction(String transid, Lgtestc1CommArea request, byte[] area) {
        CicsTask.Region region = cicsTasks.region();
        CicsTask task = region.transaction(transid, request, area);
        region.run(task, PROGRAM, this::runTask);
        lastAnswerBytes = task.returnedBytes();
        return task.returned(Lgtestc1CommArea.class);
    }

    /** The bytes the last byte-carrying handleTransaction's RETURN passed on (a copy; null: none). */
    public byte[] lastAnswerBytes() {
        return DetCics.copyBytes(lastAnswerBytes);
    }
}
