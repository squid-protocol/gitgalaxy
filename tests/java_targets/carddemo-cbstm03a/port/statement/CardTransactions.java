package com.gitgalaxy.modernized.statement;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** Every transaction of the run, by card. */
public final class CardTransactions {

    private static final int MOST_CARDS = 51;
    private static final int MOST_PER_CARD = 10;

    private final Map<String, List<CardTransaction>> byCard = new HashMap<>();

    /** The COBOL tables have these limits and no check: one transaction more would overwrite other data. Here it stops. */
    public void add(CardTransaction transaction) {
        List<CardTransaction> ofCard = byCard.computeIfAbsent(transaction.cardNumber(), card -> new ArrayList<>());
        ofCard.add(transaction);
        if (byCard.size() > MOST_CARDS) {
            throw new IllegalStateException("transactions for more than " + MOST_CARDS + " cards");
        }
        if (ofCard.size() > MOST_PER_CARD) {
            throw new IllegalStateException("more than " + MOST_PER_CARD + " transactions for one card");
        }
    }

    /** In the order they were added. */
    public List<CardTransaction> of(String cardNumber) {
        return byCard.getOrDefault(cardNumber, List.of());
    }
}
