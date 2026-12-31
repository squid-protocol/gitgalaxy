package com.gitgalaxy.modernized.cardupdate;

import com.gitgalaxy.modernized.cardupdate.Page.Field;
import com.gitgalaxy.modernized.online.Card;
import com.gitgalaxy.modernized.online.FieldCheck;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.Messages;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.Text;

import java.util.EnumMap;
import java.util.Map;

/** The card update rules: find a card, check the changes, have them confirmed with PF5, and save them. */
public final class CardUpdate {

    public static final String TRANSACTION = "CCUP";
    public static final String PROGRAM = "COCRDUPC";
    private static final String MAP_NAME = "CCRDUPA";
    private static final String MAPSET_NAME = "COCRDUP";
    private static final String CARD_LIST = "COCRDLIC";
    private static final String CARD_LIST_MAPSET = "COCRDLI";
    private static final String MENU = "COMEN01C";
    private static final String NO_CHANGE = "No change detected with respect to values fetched.";

    /** What the card update needs from outside. */
    public interface Terminal {

        /** What the user typed; it has no security code, because the screen has none. */
        Details receive();

        void show(Page page);

        FileAnswer readCard(String cardNumber);

        FileAnswer readCardForUpdate(String cardNumber);

        FileAnswer rewriteCard(Card card);

        /** Hands over to the program the session names. */
        void leave(Session session);

        /** Stops the program: its state makes no sense. */
        void abend(String code, String message);
    }

    private final Terminal terminal;
    private final Session session;
    private final UpdateState state;
    private final Map<Field, FieldCheck> checks = new EnumMap<>(Field.class);

    /** The keys the card is looked up by. */
    private String accountId = " ".repeat(11);
    private String cardNumber = " ".repeat(16);
    private String message = "";

    public CardUpdate(Terminal terminal, Session session) {
        this.terminal = terminal;
        this.session = session;
        this.state = session.more.isEmpty() ? new UpdateState() : UpdateState.parse(session.more);
    }

    /** One turn at the terminal. */
    public void turn(String pressed) {
        String key = accepted(pressed);
        if (key.equals("PF3") || state.stage.isFinished() && listWasLast()) {
            leave();
        } else if (session.fromProgram.equals(CARD_LIST) && (session.isFirstEntry() || key.equals("PF12"))) {
            showSelectedCard();
        } else if (state.stage == Stage.NO_CARD_YET && session.isFirstEntry()
                || session.fromProgram.equals(MENU) && !session.isReEntry()) {
            startOver();
        } else if (state.stage.isFinished()) {
            forgetKeys();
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
            case "PF12" -> state.stage != Stage.NO_CARD_YET;
            default -> false;
        };
        return meaningful ? key : "ENTER";
    }

    private boolean listWasLast() {
        return session.lastMapset.equals(CARD_LIST_MAPSET);
    }

    private void leave() {
        if (listWasLast()) {
            forgetKeys();
        }
        session.backToCaller(TRANSACTION, PROGRAM, MAP_NAME, MAPSET_NAME);
        terminal.leave(session);
    }

    private void forgetKeys() {
        session.accountId = "0".repeat(11);
        session.cardNumber = "0".repeat(16);
    }

    private void startOver() {
        state.clear();
        show();
        session.reEntry();
    }

    /** Source defect, kept: the stage says a card is shown even when it was not found. */
    private void showSelectedCard() {
        session.reEntry();
        accountId = session.accountId;
        cardNumber = session.cardNumber;
        keysAreValid();
        fetchCard();
        state.stage = Stage.SHOWN;
        show();
    }

    private void process(String key) {
        Details typed = terminal.receive();
        accountId = Text.typedOrUnsent(typed.accountId());
        cardNumber = Text.typedOrUnsent(typed.cardNumber());
        if (state.stage == Stage.NO_CARD_YET) {
            search();
            return;
        }
        state.entered = new Details(accountId, cardNumber, typed.securityCode(), Text.typedOrUnsent(typed.name()),
                Text.typedOrUnsent(typed.expiryYear()), Text.typedOrUnsent(typed.expiryMonth()), typed.expiryDay(),
                Text.typedOrUnsent(typed.activeStatus()));
        checkChanges();
        if (key.equals("PF12")) {
            fetchAgain();
            state.stage = Stage.SHOWN;
        } else if (key.equals("PF5")) {
            save();
        } else if (state.stage == Stage.UNKNOWN) {
            terminal.abend("0001", "UNEXPECTED DATA SCENARIO");
        }
    }

    // ---- finding the card ----

    private void search() {
        FieldCheck account = FieldCheck.number(accountId);
        FieldCheck card = FieldCheck.number(cardNumber);
        checks.put(Field.ACCOUNT, account);
        checks.put(Field.CARD_NUMBER, card);
        complain(account, "Account number not provided", "ACCOUNT FILTER,IF SUPPLIED MUST BE A 11 DIGIT NUMBER");
        complain(card, "Card number not provided", "CARD ID FILTER,IF SUPPLIED MUST BE A 16 DIGIT NUMBER");
        session.accountId = account == FieldCheck.VALID ? accountId : "0".repeat(11);
        session.cardNumber = card == FieldCheck.VALID ? cardNumber : "0".repeat(16);
        state.entered = onlyKeys(account, card);
        if (account == FieldCheck.BLANK && card == FieldCheck.BLANK) {
            message = "No input received";
        }
        if (account == FieldCheck.VALID && card == FieldCheck.VALID && fetchCard()) {
            state.stage = Stage.SHOWN;
        }
    }

    /** What is left of the entry after a search; a refused key is not kept. */
    private Details onlyKeys(FieldCheck account, FieldCheck card) {
        String unsent = "\0".repeat(Details.WIDTH);
        String keptCard = switch (card) {
            case VALID -> cardNumber;
            case BLANK -> "0".repeat(16);
            case WRONG -> unsent.substring(0, 16);
        };
        return Details.parse((account == FieldCheck.VALID ? accountId : unsent.substring(0, 11)) + keptCard + "   "
                + unsent.substring(30));
    }

    private void keysAreValid() {
        checks.put(Field.ACCOUNT, FieldCheck.VALID);
        checks.put(Field.CARD_NUMBER, FieldCheck.VALID);
    }

    /** Source defect, kept: only the card number is looked up, so a card of another account is shown too. */
    private boolean fetchCard() {
        state.shown = Details.of(accountId, cardNumber);
        FileAnswer answer = terminal.readCard(cardNumber);
        switch (answer.response()) {
            case FileAnswer.NORMAL -> state.shown = state.shown.with(Card.parse(answer.record()));
            case FileAnswer.NOT_FOUND -> {
                checks.put(Field.ACCOUNT, FieldCheck.WRONG);
                checks.put(Field.CARD_NUMBER, FieldCheck.WRONG);
                complain("Did not find cards for this search condition");
            }
            default -> {
                if (message.isEmpty()) {
                    checks.put(Field.ACCOUNT, FieldCheck.WRONG);
                }
                message = Messages.fileError("READ", "CARDDAT", answer);
            }
        }
        return answer.normal();
    }

    /** Source defect, kept: when this fails, the name and status from before stay, and the rest is lost. */
    private void fetchAgain() {
        Details before = state.shown;
        if (!fetchCard()) {
            state.shown = state.shown.with(
                    new Card("", "", "000", before.name(), " ".repeat(10), before.activeStatus()));
        }
    }

    // ---- changing it ----

    private void checkChanges() {
        keysAreValid();
        session.accountId = Text.digits(Text.enteredNumber(state.shown.accountId()), 11);
        session.cardNumber = Text.digits(Text.enteredNumber(state.shown.cardNumber()), 16);
        boolean unchanged = state.entered.saysTheSameAs(state.shown);
        if (unchanged) {
            message = NO_CHANGE;
        }
        if (unchanged || state.stage == Stage.TO_CONFIRM) {
            for (Field field : new Field[] {Field.NAME, Field.ACTIVE_STATUS, Field.EXPIRY_MONTH, Field.EXPIRY_YEAR}) {
                checks.put(field, FieldCheck.VALID);
            }
            return;
        }
        state.stage = detailsAreValid() ? Stage.TO_CONFIRM : Stage.CHANGES_REFUSED;
    }

    private boolean detailsAreValid() {
        Details entered = state.entered;
        FieldCheck name = CardEdits.name(entered.name());
        FieldCheck status = CardEdits.activeStatus(entered.activeStatus());
        FieldCheck month = CardEdits.expiryMonth(entered.expiryMonth());
        FieldCheck year = CardEdits.expiryYear(entered.expiryYear());
        checks.put(Field.NAME, name);
        checks.put(Field.ACTIVE_STATUS, status);
        checks.put(Field.EXPIRY_MONTH, month);
        checks.put(Field.EXPIRY_YEAR, year);
        complain(name, "Card name not provided", "Card name can only contain alphabets and spaces");
        complain(status, "Card Active Status must be Y or N", "Card Active Status must be Y or N");
        complain(month, "Card expiry month must be between 1 and 12", "Card expiry month must be between 1 and 12");
        complain(year, "Invalid card expiry year", "Invalid card expiry year");
        return checks.values().stream().allMatch(check -> check == FieldCheck.VALID);
    }

    private void save() {
        FileAnswer answer = terminal.readCardForUpdate(cardNumber);
        if (!answer.normal()) {
            // Source defect, kept: with an earlier message on the screen, a card that is not locked counts as saved
            state.stage = message.isEmpty() ? Stage.LOCK_FAILED : Stage.SAVED;
            complain("Could not lock record for update");
            return;
        }
        Details current = state.shown.with(Card.parse(answer.record()));
        if (!current.equals(state.shown)) {
            state.shown = current;
            state.stage = Stage.SHOWN;
            message = "Record changed by some one else. Please review";
            return;
        }
        // Source defect, kept: the security code is written from the entry, which never has one, so it is lost
        Details entered = state.entered;
        Card changed = new Card(entered.cardNumber(), accountId, entered.securityCode(), entered.name(),
                entered.expiryDate(), entered.activeStatus());
        state.write(changed);
        if (terminal.rewriteCard(changed).normal()) {
            state.stage = Stage.SAVED;
        } else {
            state.stage = Stage.SAVE_FAILED;
            message = "Update of record failed";
        }
    }

    // ---- the screen ----

    private void complain(FieldCheck check, String whenBlank, String whenWrong) {
        if (check != FieldCheck.VALID) {
            complain(check == FieldCheck.BLANK ? whenBlank : whenWrong);
        }
    }

    /** The first complaint of a turn is the one shown. */
    private void complain(String text) {
        if (message.isEmpty()) {
            message = text;
        }
    }

    private void show() {
        terminal.show(new Page(state.stage, values(), marked(), cursor(), message));
    }

    private Map<Field, String> values() {
        Map<Field, String> values = new EnumMap<>(Field.class);
        if (session.isFirstEntry()) {
            return values;
        }
        if (!Text.isZeros(accountId)) {
            values.put(Field.ACCOUNT, accountId);
        }
        if (!Text.isZeros(cardNumber)) {
            values.put(Field.CARD_NUMBER, cardNumber);
        }
        if (state.stage != Stage.NO_CARD_YET) {
            Details details = state.stage == Stage.SHOWN ? state.shown : state.entered;
            values.put(Field.NAME, details.name());
            values.put(Field.ACTIVE_STATUS, details.activeStatus());
            values.put(Field.EXPIRY_MONTH, details.expiryMonth());
            values.put(Field.EXPIRY_YEAR, details.expiryYear());
            values.put(Field.EXPIRY_DAY, state.shown.expiryDay());
        }
        return values;
    }

    /** A missing key is marked once the user has been asked for it, a refused detail while it can be corrected. */
    private Map<Field, FieldCheck> marked() {
        Map<Field, FieldCheck> marked = new EnumMap<>(Field.class);
        for (Field field : Field.values()) {
            FieldCheck check = check(field);
            boolean key = field == Field.ACCOUNT || field == Field.CARD_NUMBER;
            boolean show = key ? check == FieldCheck.WRONG || session.isReEntry()
                    : state.stage == Stage.CHANGES_REFUSED && field != Field.EXPIRY_DAY;
            if (show && check != FieldCheck.VALID) {
                marked.put(field, check);
            }
        }
        return marked;
    }

    private FieldCheck check(Field field) {
        return checks.getOrDefault(field, FieldCheck.BLANK);
    }

    private Field cursor() {
        if (state.stage == Stage.SHOWN && !session.isFirstEntry() || message.equals(NO_CHANGE)) {
            return Field.NAME;
        }
        for (Field field : Field.values()) {
            if (field != Field.EXPIRY_DAY && check(field) != FieldCheck.VALID) {
                return field;
            }
        }
        return Field.ACCOUNT;
    }
}
