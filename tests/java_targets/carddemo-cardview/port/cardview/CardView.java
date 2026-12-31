package com.gitgalaxy.modernized.cardview;

import com.gitgalaxy.modernized.online.Card;
import com.gitgalaxy.modernized.online.FieldCheck;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.Messages;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.Text;

/** The card detail rules: which card the user asks for, and what the screen says about it. */
public final class CardView {

    public static final String TRANSACTION = "CCDL";
    public static final String PROGRAM = "COCRDSLC";
    private static final String MAP_NAME = "CCRDSLA";
    private static final String MAPSET_NAME = "COCRDSL";
    private static final String CARD_LIST = "COCRDLIC";
    private static final String CARD_LIST_MAPSET = "COCRDLI";

    /** What the card detail screen needs from outside. */
    public interface Terminal {

        SearchKeys receive();

        void show(Page page);

        FileAnswer readCard(String cardNumber);

        /** Hands over to the program the session names. */
        void leave(Session session);

        /** Ends the conversation with a line of text. */
        void giveUp(String message);
    }

    /** The account and card number a search starts from, as typed. */
    public record SearchKeys(String accountId, String cardNumber) { }

    /**
     * What the screen shows. {@code accountId} and {@code cardNumber} are null when there is none to show;
     * {@code card} is null until one is found.
     */
    public record Page(String accountId, FieldCheck accountCheck, String cardNumber, FieldCheck cardCheck,
            boolean searched, boolean keysLocked, Card card, String message) { }

    private final Terminal terminal;
    private final Session session;

    private SearchKeys keys = new SearchKeys(" ".repeat(11), " ".repeat(16));
    private FieldCheck accountCheck = FieldCheck.BLANK;
    private FieldCheck cardCheck = FieldCheck.BLANK;
    private Card card;
    private String message = "";

    public CardView(Terminal terminal, Session session) {
        this.terminal = terminal;
        this.session = session;
    }

    /** One turn at the terminal. Any key but PF3 acts as ENTER. */
    public void turn(String key) {
        if (key.equals("PF3")) {
            session.backToCaller(TRANSACTION, PROGRAM, MAP_NAME, MAPSET_NAME);
            terminal.leave(session);
        } else if (session.isFirstEntry()) {
            if (cameFromCardList()) {
                keys = new SearchKeys(session.accountId, session.cardNumber);
                findCard();
            }
            show();
        } else if (session.isReEntry()) {
            search(terminal.receive());
            show();
        } else {
            terminal.giveUp("UNEXPECTED DATA SCENARIO");
        }
    }

    private boolean cameFromCardList() {
        return session.fromProgram.equals(CARD_LIST);
    }

    private void search(SearchKeys typed) {
        keys = new SearchKeys(Text.typedOrUnsent(typed.accountId()), Text.typedOrUnsent(typed.cardNumber()));
        checkAccount();
        checkCardNumber();
        if (accountCheck == FieldCheck.BLANK && cardCheck == FieldCheck.BLANK) {
            message = "No input received";
        }
        if (accountCheck == FieldCheck.VALID && cardCheck == FieldCheck.VALID) {
            findCard();
        }
    }

    private void checkAccount() {
        accountCheck = FieldCheck.number(keys.accountId());
        session.accountId = accountCheck == FieldCheck.VALID ? keys.accountId() : "0".repeat(11);
        switch (accountCheck) {
            case BLANK -> complain("Account number not provided");
            case WRONG -> complain("ACCOUNT FILTER,IF SUPPLIED MUST BE A 11 DIGIT NUMBER");
            default -> { }
        }
    }

    private void checkCardNumber() {
        cardCheck = FieldCheck.number(keys.cardNumber());
        session.cardNumber = cardCheck == FieldCheck.VALID ? keys.cardNumber() : "0".repeat(16);
        switch (cardCheck) {
            case BLANK -> complain("Card number not provided");
            case WRONG -> complain("CARD ID FILTER,IF SUPPLIED MUST BE A 16 DIGIT NUMBER");
            default -> { }
        }
    }

    /** Source defect, kept: only the card number is looked up, so a card of another account is shown too. */
    private void findCard() {
        FileAnswer answer = terminal.readCard(keys.cardNumber());
        switch (answer.response()) {
            case FileAnswer.NORMAL -> card = Card.parse(answer.record());
            case FileAnswer.NOT_FOUND -> {
                accountCheck = FieldCheck.WRONG;
                cardCheck = FieldCheck.WRONG;
                complain("Did not find cards for this search condition");
            }
            default -> {
                accountCheck = FieldCheck.WRONG;
                message = Messages.fileError("READ", "CARDDAT", answer);
            }
        }
    }

    /** The first complaint of a turn is the one shown. */
    private void complain(String text) {
        if (message.isEmpty()) {
            message = text;
        }
    }

    private void show() {
        terminal.show(new Page(Text.number(session.accountId) == 0 ? null : keys.accountId(), accountCheck,
                Text.number(session.cardNumber) == 0 ? null : keys.cardNumber(), cardCheck,
                session.isReEntry(), cameFromCardList() && session.lastMapset.equals(CARD_LIST_MAPSET), card, message));
        session.reEntry();
    }
}
