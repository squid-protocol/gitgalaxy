package com.gitgalaxy.modernized.online;

import java.util.function.Consumer;

/** Finds the transaction with the highest id: a new one gets the id after it. */
public final class LastTransaction {

    private LastTransaction() {
    }

    /** The last transaction, or {@link Transaction#NONE}; {@code report} is told of every step that fails. */
    public static Transaction read(OnlineTask online, CardDemoFile<?> transactions, Consumer<String> report) {
        FileAnswer browse = online.startBrowse(transactions, Transaction.AFTER_ALL);
        if (browse.response() == FileAnswer.NOT_FOUND) {
            report.accept("Transaction ID NOT found...");
        } else if (!browse.normal()) {
            online.logFailure(browse);
            report.accept("Unable to lookup Transaction...");
        }
        FileAnswer last = online.readPrevious(transactions, Transaction.AFTER_ALL);
        if (!last.normal() && last.response() != FileAnswer.END_OF_FILE) {
            online.logFailure(last);
            report.accept("Unable to lookup Transaction...");
        }
        online.endBrowse(transactions);
        return last.normal() ? Transaction.parse(last.record()) : Transaction.NONE;
    }
}
