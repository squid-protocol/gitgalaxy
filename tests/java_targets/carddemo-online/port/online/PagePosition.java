package com.gitgalaxy.modernized.online;

/** Where a list of pages stands between two tasks. */
public abstract class PagePosition {

    public String firstId;
    public String lastId;
    public String page = "0".repeat(8);
    public String hasNextPage = "N";

    protected PagePosition(int idWidth) {
        firstId = " ".repeat(idWidth);
        lastId = " ".repeat(idWidth);
    }

    long pageNumber() {
        return Text.number(page);
    }

    void moveTo(long pageNumber) {
        page = Text.digits(pageNumber, 8);
    }

    boolean hasNextPage() {
        return "Y".equals(hasNextPage);
    }

    void hasNextPage(boolean next) {
        hasNextPage = next ? "Y" : "N";
    }
}
