package com.gitgalaxy.modernized.accountupdate;

import com.gitgalaxy.modernized.online.Account;
import com.gitgalaxy.modernized.online.Customer;
import com.gitgalaxy.modernized.online.FieldCheck;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.Text;

import java.time.LocalDate;
import java.util.EnumMap;
import java.util.Map;

/** The account update rules: find an account, check the changes, have them confirmed with PF5, and save them. */
public final class AccountUpdate {

    public static final String TRANSACTION = "CAUP";
    public static final String PROGRAM = "COACTUPC";
    private static final String MAP_NAME = "CACTUPA";
    private static final String MAPSET_NAME = "COACTUP";
    private static final String MENU = "COMEN01C";
    private static final String NO_CHANGE = "No change detected with respect to values fetched.";

    /** What the account update needs from outside. */
    public interface Terminal {

        /** What the user typed, for every field. */
        Map<FormField, String> receive();

        void show(Page page);

        FileAnswer readCrossReference(String accountId);

        FileAnswer readAccount(String accountId);

        FileAnswer readCustomer(String customerId);

        FileAnswer readAccountForUpdate(String accountId);

        FileAnswer readCustomerForUpdate(String customerId);

        FileAnswer rewriteAccount(Account account);

        FileAnswer rewriteCustomer(Customer customer);

        /** Undoes what this turn has written. */
        void rollback();

        LocalDate today();

        /** Asks the date service about a date, {@code YYYYMMDD}. */
        DateVerdict checkDate(String date);

        /** Hands over to the program the session names. */
        void leave(Session session);

        /** Stops the program: its state makes no sense. */
        void abend(String code, String message);
    }

    private final Terminal terminal;
    private final Session session;
    private final UpdateState state;
    private final Findings findings = new Findings();

    private TypedScreen typed = new TypedScreen(Map.of());
    /** The account number as typed. */
    private String accountId = " ".repeat(11);

    public AccountUpdate(Terminal terminal, Session session) {
        this.terminal = terminal;
        this.session = session;
        this.state = session.more.isEmpty() ? new UpdateState() : UpdateState.parse(session.more);
    }

    /** One turn at the terminal. */
    public void turn(String pressed) {
        String key = accepted(pressed);
        if (key.equals("PF3")) {
            session.backToCaller(TRANSACTION, PROGRAM, MAP_NAME, MAPSET_NAME);
            terminal.leave(session);
        } else if (state.stage == Stage.NO_ACCOUNT_YET && session.isFirstEntry()
                || session.fromProgram.equals(MENU) && !session.isReEntry()) {
            startOver();
        } else if (state.stage.isFinished()) {
            session.accountId = "0".repeat(11);
            session.firstEntry();
            startOver();
        } else {
            process(key);
            show();
        }
        session.more = state.format();
    }

    /** A key that means nothing at this stage acts as ENTER. */
    private String accepted(String key) {
        boolean meaningful = switch (key) {
            case "PF3" -> true;
            case "PF5" -> state.stage == Stage.TO_CONFIRM;
            case "PF12" -> state.stage != Stage.NO_ACCOUNT_YET;
            default -> false;
        };
        return meaningful ? key : "ENTER";
    }

    private void startOver() {
        state.clear();
        show();
        session.reEntry();
    }

    private void process(String key) {
        typed = new TypedScreen(terminal.receive());
        accountId = typed.get(FormField.ACCOUNT);
        String number = Text.digits(Text.enteredNumber(accountId), 11);
        boolean searching = state.stage == Stage.NO_ACCOUNT_YET;
        if (searching) {
            checkAccountId();
            state.shown = new Details(AccountDetails.UNSENT, state.shown.customer());
            state.entered = Details.of(number);
        } else {
            findings.mark(FormField.ACCOUNT, FieldCheck.VALID);
            state.entered = typed.details();
            checkChanges();
        }
        if (searching || key.equals("PF12")) {
            if (findings.isValid(FormField.ACCOUNT)) {
                findings.say("");
                new AccountLookup(terminal, session, state, findings).find(number);
            }
        } else if (key.equals("PF5")) {
            state.stage = new AccountSaver(terminal, state, findings).save(number, session.customerId);
        } else if (state.stage == Stage.UNKNOWN) {
            terminal.abend("0001", "UNEXPECTED DATA SCENARIO");
        }
    }

    private void checkAccountId() {
        FieldCheck check = FieldCheck.WRONG;
        if (Text.isEmpty(accountId)) {
            check = FieldCheck.BLANK;
            findings.complain("No input received");
        } else if (FieldCheck.number(accountId) != FieldCheck.VALID) {
            findings.complain("Account Number if supplied must be a 11 digit Non-Zero Number");
        } else {
            check = FieldCheck.VALID;
        }
        findings.mark(FormField.ACCOUNT, check);
        session.accountId = check == FieldCheck.VALID ? accountId : "0".repeat(11);
    }

    private void checkChanges() {
        boolean unchanged = state.entered.saysTheSameAs(state.shown);
        if (unchanged) {
            findings.say(NO_CHANGE);
        }
        if (unchanged || state.stage == Stage.TO_CONFIRM) {
            return;
        }
        new ChangeChecks(typed, findings, terminal).checkAll();
        state.stage = findings.isRefused() ? Stage.CHANGES_REFUSED : Stage.TO_CONFIRM;
    }

    // ---- the screen ----

    private void show() {
        Map<FormField, String> values = values();
        String prompt = session.isFirstEntry() ? Stage.SEARCH_PROMPT : state.stage.prompt();
        terminal.show(new Page(state.stage, prompt, values, marked(), cursor(), findings.message()));
    }

    /** Source behaviour: the number typed now, not the account shown before, decides whether details are shown. */
    private Map<FormField, String> values() {
        Map<FormField, String> values = new EnumMap<>(FormField.class);
        if (session.isFirstEntry()) {
            return values;
        }
        boolean zeros = Text.isZeros(accountId);
        if (!zeros || !findings.isValid(FormField.ACCOUNT)) {
            values.put(FormField.ACCOUNT, accountId);
        }
        if (zeros || state.stage == Stage.NO_ACCOUNT_YET) {
            return values;
        }
        if (state.stage.hasChanges()) {
            typed.fillIn(values, findings);
        } else {
            findings.forgetDetails();
            state.shown.fillIn(values);
        }
        return values;
    }

    /** A missing account number is marked once the user has been asked for it, a refused detail with a valid one. */
    private Map<FormField, FieldCheck> marked() {
        boolean details = state.stage != Stage.NO_ACCOUNT_YET && findings.isValid(FormField.ACCOUNT)
                && session.isReEntry();
        Map<FormField, FieldCheck> marked = new EnumMap<>(FormField.class);
        for (FormField field : FormField.values()) {
            FieldCheck check = findings.of(field);
            boolean show = field == FormField.ACCOUNT ? check == FieldCheck.WRONG || session.isReEntry() : details;
            if (show && check != FieldCheck.VALID) {
                marked.put(field, check);
            }
        }
        return marked;
    }

    private FormField cursor() {
        if (findings.message().equals(NO_CHANGE)) {
            return FormField.ACTIVE_STATUS;
        }
        for (FormField field : FormField.values()) {
            if (!findings.isValid(field)) {
                return field;
            }
        }
        return FormField.ACCOUNT;
    }
}
