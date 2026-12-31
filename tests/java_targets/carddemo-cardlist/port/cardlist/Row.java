package com.gitgalaxy.modernized.cardlist;

import com.gitgalaxy.modernized.online.Card;

/** One card of the list, as the page holds it. */
public record Row(String accountId, String cardNumber, String activeStatus) {

    static final int WIDTH = 28;
    static final Row EMPTY = parse("\0".repeat(WIDTH));

    static Row of(Card card) {
        return new Row(card.accountId(), card.number(), card.activeStatus());
    }

    static Row parse(String text) {
        return new Row(text.substring(0, 11), text.substring(11, 27), text.substring(27, WIDTH));
    }

    String format() {
        return accountId + cardNumber + activeStatus;
    }

    public boolean isEmpty() {
        return equals(EMPTY);
    }
}
