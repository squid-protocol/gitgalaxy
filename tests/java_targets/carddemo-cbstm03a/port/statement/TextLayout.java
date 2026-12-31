package com.gitgalaxy.modernized.statement;

import com.gitgalaxy.modernized.batchjob.Text;

import java.util.ArrayList;
import java.util.List;

/** A statement as plain text, 80 characters a line. */
public final class TextLayout {

    public static final int WIDTH = 80;

    private static final String RULE = "-".repeat(WIDTH);

    private TextLayout() {
    }

    public static List<String> lines(Statement statement) {
        List<String> lines = new ArrayList<>();
        lines.add("*".repeat(31) + "START OF STATEMENT" + "*".repeat(31));
        addressee(lines, statement.customer());
        basicDetails(lines, statement);
        transactions(lines, statement);
        lines.add("*".repeat(32) + "END OF STATEMENT" + "*".repeat(32));
        return lines;
    }

    private static void addressee(List<String> lines, Customer customer) {
        lines.add(customer.name());
        lines.add(customer.addressLine1());
        lines.add(customer.addressLine2());
        lines.add(customer.cityLine());
    }

    private static void basicDetails(List<String> lines, Statement statement) {
        lines.add(RULE);
        lines.add(" ".repeat(33) + "Basic Details");
        lines.add(RULE);
        lines.add("Account ID         :" + statement.accountId());
        lines.add("Current Balance    :" + PrintedAmount.withZeros(statement.balance()));
        lines.add("FICO Score         :" + statement.customer().ficoScore());
        lines.add(RULE);
    }

    private static void transactions(List<String> lines, Statement statement) {
        lines.add(" ".repeat(30) + "TRANSACTION SUMMARY");
        lines.add(RULE);
        lines.add(Text.fit("Tran ID", 16) + Text.fit("Tran Details", 51) + "  Tran Amount");
        lines.add(RULE);
        for (CardTransaction transaction : statement.transactions()) {
            lines.add(transaction.id() + " " + Text.fit(transaction.description(), 49) + "$"
                    + PrintedAmount.withSpaces(transaction.amount()));
        }
        lines.add(RULE);
        lines.add(Text.fit("Total EXP:", 66) + "$" + PrintedAmount.withSpaces(statement.total()));
    }
}
