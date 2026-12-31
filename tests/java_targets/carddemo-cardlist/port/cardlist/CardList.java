package com.gitgalaxy.modernized.cardlist;

import com.gitgalaxy.modernized.online.Card;
import com.gitgalaxy.modernized.online.FieldCheck;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.Messages;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.Text;

import java.util.Set;
import java.util.TreeSet;
import java.util.stream.IntStream;

/** The card list rules: seven cards a page, narrowed by account and card; S shows a card and U updates it. */
public final class CardList {

    public static final String TRANSACTION = "CCLI";
    public static final String PROGRAM = "COCRDLIC";
    private static final String MAP_NAME = "CCRDLIA";
    private static final String MAPSET_NAME = "COCRDLI";
    private static final String MENU = "COMEN01C";
    private static final String CARD_VIEW = "COCRDSLC";
    private static final String CARD_UPDATE = "COCRDUPC";
    private static final String NOTHING_FOUND = "NO RECORDS FOUND FOR THIS SEARCH CONDITION.";
    private static final String NO_CARD = " ".repeat(16);
    private static final int NOTHING_CHOSEN = -1;

    /** What the user typed: the filters, and one character in front of each row. */
    public record Typed(String account, String card, String choices) { }

    /** What the card list needs from outside. */
    public interface Terminal {

        Typed receive();

        void show(Listing listing);

        /** Starts reading the cards in order, at the first one not below {@code cardNumber}. */
        void startBrowse(String cardNumber);

        FileAnswer readNext(String cardNumber);

        FileAnswer readPrevious(String cardNumber);

        void endBrowse();

        /** Hands over to {@code program} for good. */
        void leave(String program, Session session);
    }

    private final Terminal terminal;
    private Session session;
    private CardPage page;

    private Typed typed = new Typed("", "", " ".repeat(CardPage.ROWS));
    private FieldCheck accountFilter = FieldCheck.BLANK;
    private FieldCheck cardFilter = FieldCheck.BLANK;
    private final Set<Integer> wrongChoices = new TreeSet<>();
    private int chosen = NOTHING_CHOSEN;
    private String message = "";

    /** The card last read, and the key the browse stands on. */
    private Card card = new Card(NO_CARD, "0".repeat(11), "000", " ".repeat(50), " ".repeat(10), " ");
    private String position = NO_CARD;

    public CardList(Terminal terminal, Session session) {
        this.terminal = terminal;
        this.session = session;
        this.page = session.more.isEmpty() ? new CardPage() : CardPage.parse(session.more);
    }

    /** One turn at the terminal, {@code first} when the user has just called the list up; answers what is kept. */
    public Session turn(String pressed, boolean first) {
        if (first) {
            session.leave(TRANSACTION, PROGRAM, MAP_NAME, MAPSET_NAME);
        }
        boolean ownScreen = session.fromProgram.equals(PROGRAM);
        if (session.isFirstEntry() && !ownScreen) {
            page = new CardPage();
        }
        if (ownScreen && !first) {
            receive();
        }
        String key = Set.of("PF3", "PF7", "PF8").contains(pressed) ? pressed : "ENTER";
        if (key.equals("PF3") && ownScreen) {
            session.toProgram = MENU;
            leaveFor(MENU);
        }
        if (!key.equals("PF8")) {
            page.forgetEndShown();
        }
        act(key, ownScreen);
        session.fromTransaction = TRANSACTION;
        session.fromProgram = PROGRAM;
        session.lastMap = MAP_NAME;
        session.lastMapset = MAPSET_NAME;
        session.more = page.format();
        return session;
    }

    private void act(String key, boolean ownScreen) {
        if (isRefused()) {
            // Source defect, kept: a wrong choice brings back the first cards under the old page number
            if (!hasWrongFilter()) {
                readForward(NO_CARD);
            }
        } else if (key.equals("PF7") && page.isFirst()) {
            readForward(page.firstCard());
        } else if (key.equals("PF3") || session.isReEntry() && !ownScreen) {
            startOver();
        } else if (key.equals("PF8") && page.hasAnotherPage()) {
            page.turnForward();
            readForward(page.nextCard());
        } else if (key.equals("PF7")) {
            page.turnBack();
            readBackward();
        } else if (key.equals("ENTER") && chosen != NOTHING_CHOSEN) {
            openChosenCard();
        } else {
            readForward(page.firstCard());
        }
        show(key);
    }

    private void startOver() {
        session = new Session();
        session.leave(TRANSACTION, PROGRAM, MAP_NAME, MAPSET_NAME);
        page = new CardPage();
        readForward(NO_CARD);
    }

    private void leaveFor(String program) {
        session.leave(TRANSACTION, PROGRAM, MAP_NAME, MAPSET_NAME);
        terminal.leave(program, session);
    }

    private void openChosenCard() {
        Row row = page.row(chosen);
        session.accountId = Text.digits(Text.enteredNumber(row.accountId()), 11);
        session.cardNumber = Text.digits(Text.enteredNumber(row.cardNumber()), 16);
        leaveFor(typed.choices().charAt(chosen) == 'S' ? CARD_VIEW : CARD_UPDATE);
    }

    // ---- what the user typed ----

    private void receive() {
        typed = terminal.receive();
        accountFilter = FieldCheck.number(typed.account());
        cardFilter = FieldCheck.number(typed.card());
        session.accountId = accountFilter == FieldCheck.VALID ? typed.account() : "0".repeat(11);
        session.cardNumber = cardFilter == FieldCheck.VALID ? typed.card() : "0".repeat(16);
        if (accountFilter == FieldCheck.WRONG) {
            message = "ACCOUNT FILTER,IF SUPPLIED MUST BE A 11 DIGIT NUMBER";
        } else if (cardFilter == FieldCheck.WRONG) {
            message = "CARD ID FILTER,IF SUPPLIED MUST BE A 16 DIGIT NUMBER";
        } else {
            checkChoices();
        }
    }

    private void checkChoices() {
        long made = typed.choices().chars().filter(CardList::isChoice).count();
        if (made > 1) {
            message = "PLEASE SELECT ONLY ONE RECORD TO VIEW OR UPDATE";
        }
        for (int row = 0; row < CardPage.ROWS; row++) {
            char choice = typed.choices().charAt(row);
            if (isChoice(choice)) {
                chosen = row;
                if (made > 1) {
                    wrongChoices.add(row);
                }
            } else if (choice != ' ' && choice != 0) {
                wrongChoices.add(row);
                complain("INVALID ACTION CODE");
            }
        }
    }

    private static boolean isChoice(int choice) {
        return choice == 'S' || choice == 'U';
    }

    private boolean hasWrongFilter() {
        return accountFilter == FieldCheck.WRONG || cardFilter == FieldCheck.WRONG;
    }

    private boolean isRefused() {
        return hasWrongFilter() || !wrongChoices.isEmpty();
    }

    private void complain(String text) {
        if (message.isEmpty()) {
            message = text;
        }
    }

    // ---- reading a page ----

    private void readForward(String start) {
        startPage(start);
        int found = 0;
        while (found < CardPage.ROWS) {
            FileAnswer answer = read(terminal.readNext(position));
            if (!hasCard(answer)) {
                endForward(answer, found);
                break;
            }
            if (isWanted(card)) {
                page.put(found, card);
                found++;
                if (found == 1) {
                    page.startsWith(card);
                    page.hasCards();
                }
            }
        }
        if (found == CardPage.ROWS) {
            lookAhead();
        }
        terminal.endBrowse();
    }

    private void endForward(FileAnswer answer, int found) {
        if (answer.response() != FileAnswer.END_OF_FILE) {
            readFailed(answer);
            return;
        }
        endOfFile();
        page.isFollowedBy(card);
        if (page.isFirst() && found == 0) {
            message = NOTHING_FOUND;
        }
    }

    /** Source defect, kept: the card after a full page counts as another page even when the filters exclude it. */
    private void lookAhead() {
        page.isFollowedBy(card);
        FileAnswer answer = read(terminal.readNext(position));
        if (hasCard(answer)) {
            page.isFollowedBy(card);
        } else if (answer.response() == FileAnswer.END_OF_FILE) {
            endOfFile();
        } else {
            readFailed(answer);
        }
    }

    private void endOfFile() {
        page.setAnotherPage(false);
        complain("NO MORE RECORDS TO SHOW");
    }

    /**
     * Fills the page from its last row up. Source defect, kept: with too few cards before it, the page stays partly
     * empty and the end of the file is reported as an error.
     */
    private void readBackward() {
        page.isFollowedByThisPage();
        startPage(page.firstCard());
        FileAnswer answer = read(terminal.readPrevious(position));
        int row = CardPage.ROWS;
        while (hasCard(answer) && row > 0) {
            answer = read(terminal.readPrevious(position));
            if (hasCard(answer) && isWanted(card)) {
                row--;
                page.put(row, card);
            }
        }
        if (hasCard(answer)) {
            page.startsWith(card);
        } else {
            readFailed(answer);
        }
        terminal.endBrowse();
    }

    private void startPage(String start) {
        page.clearRows();
        page.setAnotherPage(true);
        position = start;
        terminal.startBrowse(start);
    }

    private FileAnswer read(FileAnswer answer) {
        if (answer.normal()) {
            card = Card.parse(answer.record());
            position = card.number();
        }
        return answer;
    }

    private static boolean hasCard(FileAnswer answer) {
        return answer.normal() || answer.response() == FileAnswer.DUPLICATE_RECORD;
    }

    private boolean isWanted(Card found) {
        return (accountFilter != FieldCheck.VALID || found.accountId().equals(typed.account()))
                && (cardFilter != FieldCheck.VALID || found.number().equals(typed.card()));
    }

    private void readFailed(FileAnswer answer) {
        message = Messages.fileError("READ", "CARDDAT", answer);
    }

    // ---- the screen ----

    private void show(String key) {
        String prompt = prompt(key);
        terminal.show(new Listing(page.number(), shown(accountFilter, typed.account(), session.accountId),
                shown(cardFilter, typed.card(), session.cardNumber), accountFilter == FieldCheck.WRONG,
                cardFilter == FieldCheck.WRONG, IntStream.range(0, CardPage.ROWS).mapToObj(page::row).toList(),
                typed.choices(), wrongChoices, message, message.equals(NOTHING_FOUND) ? "" : prompt));
    }

    /** What the user is told to do; at either end of the list there is a message in its place. */
    private String prompt(String key) {
        if (hasWrongFilter()) {
            return "";
        }
        // Source defect, kept: going back from page 2 to page 1 says so too
        if (key.equals("PF7") && page.isFirst()) {
            message = "NO PREVIOUS PAGES TO DISPLAY";
            return "";
        }
        if (key.equals("PF8") && page.isLast()) {
            if (page.isEndShown()) {
                message = "NO MORE PAGES TO DISPLAY";
                return "";
            }
            page.showEnd();
        }
        return "TYPE S FOR DETAIL, U TO UPDATE ANY RECORD";
    }

    /** The filter as typed, or the key the user came with; null when there is none. */
    private String shown(FieldCheck filter, String entered, String fromSession) {
        if (session.isFirstEntry() && session.fromProgram.equals(MENU)) {
            return null;
        }
        if (filter != FieldCheck.BLANK) {
            return entered;
        }
        return Text.isZeros(fromSession) ? null : fromSession;
    }
}
