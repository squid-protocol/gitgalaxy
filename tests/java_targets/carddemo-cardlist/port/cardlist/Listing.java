package com.gitgalaxy.modernized.cardlist;

import java.util.List;
import java.util.Set;

/**
 * What the card list screen shows. A null filter is not sent. {@code choices} holds what stands in front of each row,
 * and {@code wrongChoices} the rows, counted from 0, whose choice was refused.
 */
public record Listing(String pageNumber, String accountFilter, String cardFilter, boolean accountWrong,
        boolean cardWrong, List<Row> rows, String choices, Set<Integer> wrongChoices, String message, String prompt) {

    boolean hasWrongFilter() {
        return accountWrong || cardWrong;
    }

    /** With a wrong filter nothing can be chosen, nor on a row without a card. */
    public boolean canChoose(int row) {
        return !hasWrongFilter() && !rows.get(row).isEmpty();
    }

    public boolean isAccepted() {
        return !hasWrongFilter() && wrongChoices.isEmpty();
    }
}
