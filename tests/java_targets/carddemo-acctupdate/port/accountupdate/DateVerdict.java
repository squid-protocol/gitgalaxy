package com.gitgalaxy.modernized.accountupdate;

/** What the date service says about a date: severity 0000 accepts it, any other comes with a message number. */
public record DateVerdict(String severity, String message) {

    boolean isDate() {
        return severity.equals("0000");
    }
}
