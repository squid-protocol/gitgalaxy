package com.gitgalaxy.modernized.account;

import com.gitgalaxy.modernized.dto.contract.CarddemoCommarea;

import java.math.BigDecimal;
import java.time.LocalDateTime;
import java.util.EnumMap;
import java.util.Locale;
import java.util.Map;

/** Account update (COACTUPC): one pseudo-conversational turn. Search, show, edit, confirm, write. */
public final class AccountUpdate {

    // The conversation state (ACUP-CHANGE-ACTION), kept between turns.
    public static final char NOT_FETCHED = '\0';
    public static final char SHOWING = 'S';
    public static final char REJECTED = 'E';
    public static final char AWAITING_CONFIRM = 'N';
    public static final char SAVED = 'C';
    public static final char LOCK_FAILED = 'L';
    public static final char SAVE_FAILED = 'F';

    private static final String NO_CHANGE = "No change detected with respect to values fetched.";
    private static final String CANNOT_LOCK_ACCOUNT = "Could not lock account record for update";
    private static final String CANNOT_LOCK_CUSTOMER = "Could not lock customer record for update";
    private static final String CHANGED_ELSEWHERE = "Record changed by some one else. Please review";
    private static final String UPDATE_FAILED = "Update of record failed";

    /** A field's edit result; a field with no entry is valid. */
    public enum Flag { VALID, NOT_OK, BLANK }

    /** The values the program compares, edits and writes. Money is in its stored zoned form. */
    public static final class Details {
        public String acctId, status, currBal, creditLimit, cashLimit, openDate, expiryDate, reissueDate,
                cycCredit, cycDebit, groupId;
        public String custId, first, middle, last, address1, address2, city, state, country, zip,
                phone1, phone2, ssn, govtId, dob, eftId, priHolder, fico;

        public static Details blank() {
            Details d = new Details();
            d.acctId = spaces(11);
            d.status = spaces(1);
            d.blankAccount(spaces(12), spaces(8), spaces(10));
            d.custId = spaces(9);
            d.first = d.middle = d.last = spaces(25);
            d.address1 = d.address2 = d.city = spaces(50);
            d.state = spaces(2);
            d.country = spaces(3);
            d.zip = spaces(10);
            d.phone1 = d.phone2 = spaces(15);
            d.ssn = spaces(9);
            d.govtId = spaces(20);
            d.dob = spaces(8);
            d.eftId = spaces(10);
            d.priHolder = spaces(1);
            d.fico = spaces(3);
            return d;
        }

        private void blankAccount(String money, String date, String group) {
            currBal = creditLimit = cashLimit = cycCredit = cycDebit = money;
            openDate = expiryDate = reissueDate = date;
            groupId = group;
        }
    }

    public record AccountData(String id, String status, String currBal, String creditLimit, String cashLimit,
            String openDate, String expiryDate, String reissueDate, String cycCredit, String cycDebit,
            String groupId) {
        /** What the record area holds when the account was not read: signed zeros, spaces elsewhere. */
        static final AccountData NONE = unread("00000000000{");

        /** The same with the customer not read either: the oracle then writes the zeros unsigned. */
        static final AccountData NEITHER = unread("000000000000");

        private static AccountData unread(String zero) {
            return new AccountData("0".repeat(11), " ", zero, zero, zero, " ".repeat(10), " ".repeat(10),
                    " ".repeat(10), zero, zero, " ".repeat(10));
        }
    }

    public record CustomerData(String id, String first, String middle, String last, String address1,
            String address2, String city, String state, String country, String zip, String phone1,
            String phone2, String ssn, String govtId, String dob, String eftId, String priHolder, String fico) {
        static final CustomerData NONE = new CustomerData("0".repeat(9), " ".repeat(25), " ".repeat(25),
                " ".repeat(25), " ".repeat(50), " ".repeat(50), " ".repeat(50), "  ", "   ", " ".repeat(10),
                " ".repeat(15), " ".repeat(15), "0".repeat(9), " ".repeat(20), " ".repeat(10), " ".repeat(10),
                " ", "000");
    }

    public record XrefData(String custId, String cardNum) { }

    /** A file read: the record when the response is normal (0). */
    public record Read<T>(int resp, int resp2, T record) {
        boolean ok() {
            return resp == 0;
        }
    }

    public record DateCheck(String severity, String messageNumber) { }

    /** What the program needs from the number formats of the platform. */
    public interface Numbers {
        /** The value of a typed amount (TEST-NUMVAL-C / NUMVAL-C); null when it is not one. */
        BigDecimal amount(String typed);

        /** The value of a typed number (TEST-NUMVAL / NUMVAL); null when it is not one. */
        BigDecimal number(String typed);

        DateCheck checkDate(String yyyymmdd);
    }

    /** Everything outside the rules: the terminal, the three files and the transaction monitor. */
    public interface Region extends Numbers {
        /** The map as typed, by screen field name. */
        Map<String, String> receive();

        void send(UpdateScreen screen);

        Read<XrefData> cardXref(String accountKey);

        Read<AccountData> account(String accountKey, boolean forUpdate);

        Read<CustomerData> customer(String customerKey, boolean forUpdate);

        int rewriteAccount(Details changed);

        int rewriteCustomer(Details changed);

        void rollback();

        void syncpoint();

        /** Transfers control to the program named in the session. */
        void transfer(CarddemoCommarea session);

        void abend(String code, String culprit, String reason, String message);

        LocalDateTime now();
    }

    /** What one turn keeps and another does not: flags, messages and what was found. */
    static final class Turn {
        final Map<UpdateScreen.Item, Flag> flags = new EnumMap<>(UpdateScreen.Item.class);
        /** The amounts as typed: what the signed-amount edit judges and a refused field shows again. */
        final Map<UpdateScreen.Item, String> amounts = new EnumMap<>(UpdateScreen.Item.class);
        Flag accountKey = Flag.BLANK;
        boolean inputError;
        boolean accountFound;
        boolean customerFound;
        String message = "";
        String typedAccountId = spaces(11);

        Flag flag(UpdateScreen.Item item) {
            return flags.getOrDefault(item, Flag.VALID);
        }

        /** The first message of a turn wins. */
        void say(String text) {
            if (message.isEmpty()) {
                message = text;
            }
        }
    }

    public CarddemoCommarea session;
    public char action = NOT_FETCHED;
    public Details before = Details.blank();
    public Details after = Details.blank();

    private final Region region;
    private Turn turn = new Turn();

    public AccountUpdate(Region region) {
        this.region = region;
    }

    /** Forgets what was fetched (a fresh entry, or after a finished update). */
    private void forget() {
        before = Details.blank();
        after = Details.blank();
        action = NOT_FETCHED;
    }

    /** Runs one turn; false means control was transferred and nothing is to be returned. */
    public boolean turn(String aid, boolean fresh) {
        if (fresh) {
            session = blankSession();
            session.setCdemoPgmContext(0);
            forget();
        }
        String key = accepted(aid);
        if (key.equals("PF3")) {
            leave();
            return false;
        }
        boolean fromMenu = "COMEN01C".equals(session.getCdemoFromProgram()) && !reentered();
        if ((action == NOT_FETCHED || action == ' ') && !reentered() || fromMenu) {
            showFreshSearch();
        } else if (action == SAVED || action == LOCK_FAILED || action == SAVE_FAILED) {
            forget();
            session.setCdemoAcctId(0L);
            session.setCdemoPgmContext(0);
            showFreshSearch();
        } else {
            receiveAndEdit();
            decide(key);
            show();
            session.setCdemoPgmContext(1);
        }
        return true;
    }

    private void showFreshSearch() {
        forget();
        show();
        session.setCdemoPgmContext(1);
        action = NOT_FETCHED;
    }

    private boolean reentered() {
        return Integer.valueOf(1).equals(session.getCdemoPgmContext());
    }

    private boolean fetched() {
        return action != NOT_FETCHED && action != ' ';
    }

    /** PF13-24 repeat PF1-12; a key with no meaning here counts as ENTER. */
    private String accepted(String aid) {
        String key = aid;
        if (key.startsWith("PF")) {
            int number = Integer.parseInt(key.substring(2));
            key = "PF" + (number > 12 ? number - 12 : number);
        }
        boolean valid = key.equals("ENTER") || key.equals("PF3")
                || key.equals("PF5") && action == AWAITING_CONFIRM
                || key.equals("PF12") && fetched();
        return valid ? key : "ENTER";
    }

    private void leave() {
        String tranid = session.getCdemoFromTranid();
        String program = session.getCdemoFromProgram();
        session.setCdemoToTranid(absent(tranid) ? "CM00" : tranid);
        session.setCdemoToProgram(absent(program) ? "COMEN01C" : program);
        session.setCdemoFromTranid("CAUP");
        session.setCdemoFromProgram("COACTUPC");
        session.setCdemoUserType("U");
        session.setCdemoPgmContext(0);
        session.setCdemoLastMapset("COACTUP");
        session.setCdemoLastMap("CACTUPA");
        region.syncpoint();
        region.transfer(session);
    }

    private void receiveAndEdit() {
        Map<String, String> typed = region.receive();
        FieldEdits edits = new FieldEdits(region, turn, region.now().toLocalDate());
        turn.typedAccountId = FieldEdits.typedOrLow(typed, "ACCTSID", 11);
        Details previous = after;
        after = Details.blank();
        after.acctId = turn.typedAccountId;
        if (!fetched()) {
            after.acctId = numberText(turn.typedAccountId, 11);
            editAccountKey();
            before.blankAccount("\0".repeat(12), "\0".repeat(8), "\0".repeat(10));
            before.acctId = "\0".repeat(11);
            before.status = "\0";
            if (turn.accountKey == Flag.BLANK) {
                turn.message = "No input received";
            }
            return;
        }
        FieldEdits.copyTyped(typed, previous, after, turn, region);
        turn.accountFound = true;
        turn.customerFound = true;
        turn.accountKey = Flag.VALID;
        if (unchanged()) {
            turn.say(NO_CHANGE);
        }
        if (turn.message.equals(NO_CHANGE) || action == AWAITING_CONFIRM || action == SAVED) {
            return;
        }
        action = REJECTED;
        edits.editAll(after);
        if (!turn.inputError) {
            action = AWAITING_CONFIRM;
        }
    }

    /** A move of typed text to a numeric field: digits right-aligned, anything else zero. */
    private static String numberText(String typed, int width) {
        String text = typed.replace('\0', ' ').strip();
        return FieldEdits.numeric(text) && text.length() <= width
                ? "0".repeat(width - text.length()) + text : "0".repeat(width);
    }

    private void editAccountKey() {
        String id = turn.typedAccountId;
        if (absent(id)) {
            turn.inputError = true;
            turn.accountKey = Flag.BLANK;
            turn.say("Account number not provided");
            session.setCdemoAcctId(0L);
        } else if (!FieldEdits.numeric(id) || Long.parseLong(id) == 0) {
            turn.inputError = true;
            turn.accountKey = Flag.NOT_OK;
            turn.say("Account Number if supplied must be a 11 digit Non-Zero Number");
            session.setCdemoAcctId(0L);
        } else {
            session.setCdemoAcctId(Long.parseLong(id));
            turn.accountKey = Flag.VALID;
        }
    }

    /** Area, exchange and line are compared; the punctuation between them is not. */
    private static boolean samePhone(String a, String b) {
        return a.substring(1, 4).equals(b.substring(1, 4)) && a.substring(5, 8).equals(b.substring(5, 8))
                && a.substring(9, 13).equals(b.substring(9, 13));
    }

    private boolean unchanged() {
        Details o = before;
        Details n = after;
        return n.acctId.equals(o.acctId) && upper(n.status).equals(upper(o.status))
                && n.currBal.equals(o.currBal) && n.creditLimit.equals(o.creditLimit)
                && n.cashLimit.equals(o.cashLimit) && n.openDate.equals(o.openDate)
                && n.expiryDate.equals(o.expiryDate) && n.reissueDate.equals(o.reissueDate)
                && n.cycCredit.equals(o.cycCredit) && n.cycDebit.equals(o.cycDebit)
                && same(n.groupId, o.groupId) && same(n.custId, o.custId) && same(n.first, o.first)
                && same(n.middle, o.middle) && same(n.last, o.last) && same(n.address1, o.address1)
                && same(n.address2, o.address2) && same(n.city, o.city) && same(n.state, o.state)
                && same(n.country, o.country) && same(n.zip, o.zip) && samePhone(n.phone1, o.phone1)
                && samePhone(n.phone2, o.phone2) && n.ssn.equals(o.ssn) && same(n.govtId, o.govtId)
                && n.dob.equals(o.dob) && n.eftId.equals(o.eftId) && same(n.priHolder, o.priHolder)
                && n.fico.equals(o.fico);
    }

    private void decide(String key) {
        if (!fetched() || key.equals("PF12")) {
            if (turn.accountKey == Flag.VALID) {
                turn.message = "";
                fetch();
                if (turn.customerFound) {
                    action = SHOWING;
                }
            }
        } else if (action == SHOWING) {
            if (!turn.inputError && !turn.message.equals(NO_CHANGE)) {
                action = AWAITING_CONFIRM;
            }
        } else if (action == AWAITING_CONFIRM && key.equals("PF5")) {
            write();
            // A customer that cannot be locked falls to "saved": the source does not test for it.
            action = switch (turn.message) {
                case CANNOT_LOCK_ACCOUNT -> LOCK_FAILED;
                case UPDATE_FAILED -> SAVE_FAILED;
                case CHANGED_ELSEWHERE -> SHOWING;
                default -> SAVED;
            };
        } else if (action == SAVED) {
            action = SHOWING;
            if (absent(session.getCdemoFromTranid())) {
                session.setCdemoAcctId(0L);
                session.setCdemoCardNum(0L);
                session.setCdemoAcctStatus("\0");
            }
        } else if (action != REJECTED && action != AWAITING_CONFIRM) {
            region.abend("0001", "COACTUPC", "", "UNEXPECTED DATA SCENARIO");
        }
    }

    // ---- reading ----

    private void fetch() {
        before = Details.blank();
        before.acctId = turn.typedAccountId;
        String key = turn.typedAccountId;
        Read<XrefData> xref = region.cardXref(key);
        if (!xref.ok()) {
            readFailed(xref, "CXACAIX", "Account:" + key + " not found in Cross ref file.  Resp:", " Reas:");
            turn.accountKey = Flag.NOT_OK;
            return;
        }
        session.setCdemoCustId((int) digits(xref.record().custId()));
        session.setCdemoCardNum(digits(xref.record().cardNum()));
        AccountData account = AccountData.NONE;
        Read<AccountData> read = region.account(key, false);
        if (read.ok()) {
            account = read.record();
            turn.accountFound = true;
        } else {
            readFailed(read, "ACCTDAT", "Account:" + key + " not found in Acct Master file.Resp:", " Reas:");
            turn.accountKey = Flag.NOT_OK;
        }
        // The source's "account not found" test never holds, so the customer is read regardless.
        String customerKey = String.format(Locale.ROOT, "%09d", session.getCdemoCustId());
        Read<CustomerData> customer = region.customer(customerKey, false);
        CustomerData found = CustomerData.NONE;
        if (customer.ok()) {
            found = customer.record();
            turn.customerFound = true;
        } else {
            account = turn.accountFound ? account : AccountData.NEITHER;
            readFailed(customer, "CUSTDAT", "CustId:" + customerKey + " not found in customer master.Resp: ",
                    " REAS:");
        }
        // Nor does the customer test: what was read, or the empty record, is remembered.
        remember(account, found, xref.record());
    }

    private void readFailed(Read<?> read, String file, String notFound, String reason) {
        turn.inputError = true;
        String resp = response(read.resp());
        String resp2 = response(read.resp2());
        if (read.resp() == 13) {
            turn.say(cut(notFound + resp + reason + resp2, 75));
        } else {
            turn.message = cut("File Error: READ     on " + pad(file, 9) + " returned RESP " + resp + ",RESP2 "
                    + resp2, 75);
        }
    }

    private static String response(int code) {
        return pad(String.format(Locale.ROOT, "%09d", code), 10);
    }

    private void remember(AccountData a, CustomerData c, XrefData xref) {
        session.setCdemoAcctId(digits(a.id()));
        session.setCdemoCustId((int) digits(c.id()));
        session.setCdemoCustFname(c.first());
        session.setCdemoCustMname(c.middle());
        session.setCdemoCustLname(c.last());
        session.setCdemoAcctStatus(a.status());
        session.setCdemoCardNum(digits(xref.cardNum()));
        Details d = Details.blank();
        d.acctId = a.id();
        d.status = a.status();
        d.currBal = a.currBal();
        d.creditLimit = a.creditLimit();
        d.cashLimit = a.cashLimit();
        d.cycCredit = a.cycCredit();
        d.cycDebit = a.cycDebit();
        d.openDate = yyyymmdd(a.openDate());
        d.expiryDate = yyyymmdd(a.expiryDate());
        d.reissueDate = yyyymmdd(a.reissueDate());
        d.groupId = a.groupId();
        d.custId = c.id();
        d.ssn = c.ssn();
        d.dob = yyyymmdd(c.dob());
        d.fico = c.fico();
        d.first = c.first();
        d.middle = c.middle();
        d.last = c.last();
        d.address1 = c.address1();
        d.address2 = c.address2();
        d.city = c.city();
        d.state = c.state();
        d.country = c.country();
        d.zip = c.zip();
        d.phone1 = c.phone1();
        d.phone2 = c.phone2();
        d.govtId = c.govtId();
        d.eftId = c.eftId();
        d.priHolder = c.priHolder();
        before = d;
    }

    /** yyyy-mm-dd as eight characters. */
    private static String yyyymmdd(String date) {
        return date.substring(0, 4) + date.substring(5, 7) + date.substring(8, 10);
    }

    // ---- writing ----

    private void write() {
        String key = turn.typedAccountId;
        Read<AccountData> account = region.account(key, true);
        if (!account.ok()) {
            turn.inputError = true;
            turn.say(CANNOT_LOCK_ACCOUNT);
            return;
        }
        String customerKey = String.format(Locale.ROOT, "%09d", session.getCdemoCustId());
        Read<CustomerData> customer = region.customer(customerKey, true);
        if (!customer.ok()) {
            turn.inputError = true;
            turn.say(CANNOT_LOCK_CUSTOMER);
            return;
        }
        if (changedSinceShown(account.record(), customer.record())) {
            turn.say(CHANGED_ELSEWHERE);
            return;
        }
        if (region.rewriteAccount(after) != 0) {
            turn.message = UPDATE_FAILED;
            return;
        }
        if (region.rewriteCustomer(after) != 0) {
            turn.message = UPDATE_FAILED;
            region.rollback();
        }
    }

    private boolean changedSinceShown(AccountData a, CustomerData c) {
        Details o = before;
        return !(a.status().equals(o.status)
                && sameMoney(a.currBal(), o.currBal) && sameMoney(a.creditLimit(), o.creditLimit)
                && sameMoney(a.cashLimit(), o.cashLimit) && sameMoney(a.cycCredit(), o.cycCredit)
                && sameMoney(a.cycDebit(), o.cycDebit) && yyyymmdd(a.openDate()).equals(o.openDate)
                && yyyymmdd(a.expiryDate()).equals(o.expiryDate)
                && yyyymmdd(a.reissueDate()).equals(o.reissueDate)
                && a.groupId().toLowerCase(Locale.ROOT).equals(o.groupId.toLowerCase(Locale.ROOT))
                && upper(c.first()).equals(upper(o.first)) && upper(c.middle()).equals(upper(o.middle))
                && upper(c.last()).equals(upper(o.last)) && upper(c.address1()).equals(upper(o.address1))
                && upper(c.address2()).equals(upper(o.address2)) && upper(c.city()).equals(upper(o.city))
                && upper(c.state()).equals(upper(o.state)) && upper(c.country()).equals(upper(o.country))
                && c.zip().equals(o.zip) && c.phone1().equals(o.phone1) && c.phone2().equals(o.phone2)
                && c.ssn().equals(o.ssn) && upper(c.govtId()).equals(upper(o.govtId))
                && yyyymmdd(c.dob()).equals(o.dob) && c.eftId().equals(o.eftId)
                && c.priHolder().equals(o.priHolder) && c.fico().equals(o.fico));
    }

    private static boolean sameMoney(String a, String b) {
        return FieldEdits.money(a).compareTo(FieldEdits.money(b)) == 0;
    }

    private void show() {
        UpdateScreen screen = new UpdateScreen();
        screen.fill(this, turn, reentered(), region.now());
        region.send(screen);
    }

    // ---- small things ----

    static CarddemoCommarea blankSession() {
        CarddemoCommarea s = new CarddemoCommarea();
        s.setCdemoFromTranid(spaces(4));
        s.setCdemoFromProgram(spaces(8));
        s.setCdemoToTranid(spaces(4));
        s.setCdemoToProgram(spaces(8));
        s.setCdemoUserId(spaces(8));
        s.setCdemoUserType(" ");
        s.setCdemoPgmContext(0);
        s.setCdemoCustId(0);
        s.setCdemoCustFname(spaces(25));
        s.setCdemoCustMname(spaces(25));
        s.setCdemoCustLname(spaces(25));
        s.setCdemoAcctId(0L);
        s.setCdemoAcctStatus(" ");
        s.setCdemoCardNum(0L);
        s.setCdemoLastMap(spaces(7));
        s.setCdemoLastMapset(spaces(7));
        return s;
    }

    static boolean changesMade(char action) {
        return action == REJECTED || action == AWAITING_CONFIRM || action == SAVED || action == LOCK_FAILED
                || action == SAVE_FAILED;
    }

    static boolean noChange(Turn turn) {
        return turn.message.equals(NO_CHANGE);
    }

    static boolean absent(String value) {
        return value == null || value.chars().allMatch(c -> c == ' ') || value.chars().allMatch(c -> c == 0);
    }

    static String spaces(int width) {
        return " ".repeat(width);
    }

    static String cut(String text, int width) {
        return text.length() <= width ? text : text.substring(0, width);
    }

    static String pad(String text, int width) {
        return cut(text + spaces(Math.max(0, width - text.length())), width);
    }

    private static String upper(String value) {
        return value.toUpperCase(Locale.ROOT);
    }

    /** Equal ignoring case and surrounding spaces. */
    private static boolean same(String a, String b) {
        return upper(trim(a)).equals(upper(trim(b)));
    }

    static String trim(String value) {
        int start = 0;
        int end = value.length();
        while (start < end && value.charAt(start) == ' ') {
            start++;
        }
        while (end > start && value.charAt(end - 1) == ' ') {
            end--;
        }
        return value.substring(start, end);
    }

    private static long digits(String value) {
        String d = value.replaceAll("[^0-9]", "");
        return d.isEmpty() ? 0L : Long.parseLong(d);
    }
}
