package com.gitgalaxy.modernized.statement;

import com.gitgalaxy.modernized.batchjob.Text;

import java.util.ArrayList;
import java.util.List;

/** A statement as a web page: one table, a tag or a paragraph on each line. */
public final class HtmlLayout {

    public static final int WIDTH = 100;

    private static final String BLUE = "#1d1d96b3;";
    private static final String ORANGE = "#FFAF33;";
    private static final String GREY = "#f2f2f2;";
    private static final String GREEN = "#33FF5E;";
    private static final String TURQUOISE_CENTERED = "#33FFD1; text-align:center;";

    private static final int NAME_WIDTH = 50;
    private static final int FIELD_WIDTH = 20;
    private static final int DESCRIPTION_WIDTH = 49;

    private final List<String> lines = new ArrayList<>();

    private HtmlLayout() {
    }

    public static List<String> lines(Statement statement) {
        HtmlLayout page = new HtmlLayout();
        page.open();
        page.letterhead(statement.accountId());
        page.addressee(statement.customer());
        page.basicDetails(statement);
        page.transactions(statement.transactions());
        page.close();
        return page.lines;
    }

    private void open() {
        add("<!DOCTYPE html>", "<html lang=\"en\">", "<head>", "<meta charset=\"utf-8\">",
                "<title>HTML Table Layout</title>", "</head>", "<body style=\"margin:0px;\">",
                "<table  align=\"center\" frame=\"box\" style=\"width:70%; font:12px Segoe UI,sans-serif;\">");
    }

    private void letterhead(String accountId) {
        fullRow(BLUE, "<h3>Statement for Account Number: " + field(accountId) + "</h3>");
        fullRow(ORANGE, large("Bank of XYZ"), paragraph("410 Terry Ave N"), paragraph("Seattle WA 99999"));
    }

    private void addressee(Customer customer) {
        fullRow(GREY, large(trimmed(customer.name().substring(0, NAME_WIDTH))),
                paragraph(trimmed(customer.addressLine1())), paragraph(trimmed(customer.addressLine2())),
                paragraph(trimmed(Text.fit(customer.cityLine(), TextLayout.WIDTH))));
    }

    private void basicDetails(Statement statement) {
        fullRow(TURQUOISE_CENTERED, large("Basic Details"));
        fullRow(GREY, paragraph("Account ID         : " + field(statement.accountId())),
                paragraph("Current Balance    : " + PrintedAmount.withZeros(statement.balance())),
                paragraph("FICO Score         : " + field(statement.customer().ficoScore())));
    }

    private void transactions(List<CardTransaction> transactions) {
        fullRow(TURQUOISE_CENTERED, large("Transaction Summary"));
        transactionRow(GREEN, large("Tran ID"), large("Tran Details"), large("Amount"));
        for (CardTransaction transaction : transactions) {
            transactionRow(GREY, paragraph(upToAsterisk(transaction.id())),
                    paragraph(upToAsterisk(Text.fit(transaction.description(), DESCRIPTION_WIDTH))),
                    paragraph(PrintedAmount.withSpaces(transaction.amount())));
        }
    }

    private void close() {
        fullRow(BLUE, "<h3>End of Statement</h3>");
        add("</table>", "</body>", "</html>");
    }

    private void fullRow(String background, String... content) {
        add("<tr>", "<td colspan=\"3\" style=\"padding:0px 5px;background-color:" + background + "\">");
        add(content);
        add("</td>", "</tr>");
    }

    private void transactionRow(String background, String id, String details, String amount) {
        add("<tr>");
        cell("25%", background, "left", id);
        cell("55%", background, "left", details);
        cell("20%", background, "right", amount);
        add("</tr>");
    }

    private void cell(String width, String background, String align, String content) {
        add("<td style=\"width:" + width + "; padding:0px 5px; background-color:" + background + " text-align:" + align
                + ";\">", content, "</td>");
    }

    private void add(String... more) {
        lines.addAll(List.of(more));
    }

    private static String large(String text) {
        return "<p style=\"font-size:16px\">" + text + "</p>";
    }

    private static String paragraph(String text) {
        return "<p>" + text + "</p>";
    }

    /** The text up to its first two spaces in a row, then two spaces. A name without a middle name ends at the gap. */
    private static String trimmed(String text) {
        return Excerpt.before("  ", text) + "  ";
    }

    /** The page leaves out an asterisk in a transaction, and all that follows it. */
    private static String upToAsterisk(String text) {
        return Excerpt.before("*", text);
    }

    private static String field(String text) {
        return Text.fit(text, FIELD_WIDTH);
    }
}
