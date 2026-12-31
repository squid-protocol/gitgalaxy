package com.gitgalaxy.modernized.cardlist;

import com.gitgalaxy.modernized.online.Card;
import com.gitgalaxy.modernized.online.Text;

import java.util.Arrays;
import java.util.stream.Collectors;

/** The page of cards on the screen and the way to its neighbours: what the list remembers between turns. */
final class CardPage {

    static final int ROWS = 7;
    private static final int KEY = 27;
    private static final int COUNTERS = 2 * KEY;
    private static final int ROWS_START = COUNTERS + 4;
    private static final char ANOTHER_PAGE = 'Y';
    private static final char NO_PAGE = '\0';
    private static final char END_SHOWN = '0';
    private static final char END_NOT_SHOWN = '9';

    /** Where the next page starts: the card after this page, with its account. */
    private String next = noKey();
    /** The first card of this page, with its account. */
    private String first = noKey();
    private String number = "1";
    private char endShown = END_NOT_SHOWN;
    private char following = ' ';
    private String unused = " ";
    private final Row[] rows = new Row[ROWS];

    CardPage() {
        Arrays.fill(rows, Row.parse(" ".repeat(Row.WIDTH)));
    }

    static CardPage parse(String text) {
        CardPage page = new CardPage();
        page.next = text.substring(0, KEY);
        page.first = text.substring(KEY, COUNTERS);
        page.number = text.substring(COUNTERS, COUNTERS + 1);
        page.endShown = text.charAt(COUNTERS + 1);
        page.following = text.charAt(COUNTERS + 2);
        page.unused = text.substring(COUNTERS + 3, ROWS_START);
        for (int i = 0; i < ROWS; i++) {
            int start = ROWS_START + i * Row.WIDTH;
            page.rows[i] = Row.parse(text.substring(start, start + Row.WIDTH));
        }
        return page;
    }

    String format() {
        return next + first + number + endShown + following + unused
                + Arrays.stream(rows).map(Row::format).collect(Collectors.joining());
    }

    private static String noKey() {
        return " ".repeat(16) + "0".repeat(11);
    }

    private static String key(Card card) {
        return card.number() + card.accountId();
    }

    // ---- the rows ----

    Row row(int index) {
        return rows[index];
    }

    void put(int index, Card card) {
        rows[index] = Row.of(card);
    }

    void clearRows() {
        Arrays.fill(rows, Row.EMPTY);
    }

    // ---- where the page is ----

    String firstCard() {
        return first.substring(0, 16);
    }

    void startsWith(Card card) {
        first = key(card);
    }

    String nextCard() {
        return next.substring(0, 16);
    }

    void isFollowedBy(Card card) {
        next = key(card);
    }

    /** Going back, the next page is the one that is left. */
    void isFollowedByThisPage() {
        next = first;
    }

    String number() {
        return number;
    }

    boolean isFirst() {
        return number.equals("1");
    }

    /** Source defect, kept: the page number has one digit, so 0 comes after page 9. */
    void turnForward() {
        number = Text.digits((Text.number(number) + 1) % 10, 1);
    }

    void turnBack() {
        number = Text.digits(Math.abs(Text.number(number) - 1), 1);
    }

    /** The first card of a list makes it page 1. */
    void hasCards() {
        if (number.equals("0")) {
            number = "1";
        }
    }

    // ---- the end of the list ----

    void setAnotherPage(boolean exists) {
        following = exists ? ANOTHER_PAGE : NO_PAGE;
    }

    boolean hasAnotherPage() {
        return following == ANOTHER_PAGE;
    }

    boolean isLast() {
        return following == NO_PAGE;
    }

    /** Whether the user has been shown the last page and has asked for more. */
    boolean isEndShown() {
        return endShown == END_SHOWN;
    }

    void forgetEndShown() {
        endShown = END_NOT_SHOWN;
    }

    /** A mark that is neither of the two, which only another program could have left, stays. */
    void showEnd() {
        if (endShown == END_NOT_SHOWN) {
            endShown = END_SHOWN;
        }
    }
}
