package com.gitgalaxy.modernized.online;

/**
 * Shows a file in pages of ten records, forwards and backwards, for the screens that list users and transactions. Each
 * record starts with its id. Whatever happens on the way is shown at once, and the page is then shown again.
 */
public final class Pager {

    public static final int ROWS = 10;

    /** The file, and the screen its records are listed on. */
    public interface Terminal {

        FileAnswer startBrowse(String id);

        FileAnswer readNext(String id);

        FileAnswer readPrevious(String id);

        void endBrowse();

        void logFailure(FileAnswer answer);

        void clearRows();

        /** Fills in the row, counted from 1. */
        void fillInRow(int row, String record);

        void fillInPageNumber(String page);

        /** Empties the field with the id to start from. */
        void clearSearch();

        void show(String message);

        /** Shows the message over what is already on the screen. */
        void showOver(String message);
    }

    private final Terminal terminal;
    private final PagePosition position;
    private final int idWidth;
    private final String failureMessage;
    private String id;
    private String message = "";
    /** False once the browse has met the end of the file, or a failure. */
    private boolean reading;

    /** {@code failureMessage} is shown when the file cannot be read. */
    public Pager(Terminal terminal, PagePosition position, int idWidth, String failureMessage) {
        this.terminal = terminal;
        this.position = position;
        this.idWidth = idWidth;
        this.failureMessage = failureMessage;
    }

    /** Sets the message to show with the page, unless something else has to be said. */
    public void remark(String remark) {
        message = remark;
    }

    /** Shows the screen again as it was shown last. */
    public void showAgain() {
        terminal.show(message);
    }

    /** Lists from {@code start} (empty: from the first record) as page 1; {@code skip} leaves out the first record. */
    public void showFirstPage(String start, boolean skip) {
        position.moveTo(0);
        pageForward(startingAt(start, '\0'), skip);
    }

    /** Page 1 of a list that was refused: the browse is started, and left there with nothing read or shown. */
    public void startOnly(String start) {
        position.moveTo(0);
        startBrowse(start);
    }

    public void showNextPage() {
        if (position.hasNextPage()) {
            pageForward(startingAt(position.lastId, '\u00FF'), true);
        } else {
            terminal.showOver("You are already at the bottom of the page...");
        }
    }

    public void showPreviousPage() {
        position.hasNextPage(true);
        if (position.pageNumber() > 1) {
            pageBackward(startingAt(position.firstId, '\0'));
        } else {
            terminal.showOver("You are already at the top of the page...");
        }
    }

    private String startingAt(String start, char otherwise) {
        return Text.isEmpty(start) ? String.valueOf(otherwise).repeat(idWidth) : start;
    }

    private void pageForward(String start, boolean skipFirst) {
        if (!startBrowse(start)) {
            return;
        }
        if (skipFirst) {
            next();
        }
        if (reading) {
            terminal.clearRows();
        }
        int row = 1;
        while (reading && row <= ROWS) {
            String record = next();
            if (record != null) {
                fillInRow(row++, record);
            }
        }
        if (row > 1) {
            position.moveTo(position.pageNumber() + 1);
        }
        position.hasNextPage(reading && next() != null);
        terminal.endBrowse();
        terminal.clearSearch();
        showPage();
    }

    /** Fills the page from the bottom up, from the record before {@code start}. */
    private void pageBackward(String start) {
        if (!startBrowse(start)) {
            return;
        }
        previous();
        if (reading) {
            terminal.clearRows();
        }
        int row = ROWS;
        while (reading && row >= 1) {
            String record = previous();
            if (record != null) {
                fillInRow(row--, record);
            }
        }
        if (reading) {
            position.moveTo(previous() != null ? position.pageNumber() - 1 : 1);
        }
        terminal.endBrowse();
        showPage();
    }

    private void showPage() {
        terminal.fillInPageNumber(position.page);
        showAgain();
    }

    private void fillInRow(int row, String record) {
        terminal.fillInRow(row, record);
        if (row == 1) {
            position.firstId = id;
        }
        if (row == ROWS) {
            position.lastId = id;
        }
    }

    /** False when the file cannot be browsed at all. */
    private boolean startBrowse(String start) {
        id = start;
        FileAnswer answer = terminal.startBrowse(start);
        reading = answer.normal();
        if (reading) {
            return true;
        }
        if (answer.response() == FileAnswer.NOT_FOUND) {
            say("You are at the top of the page...");
            return true;
        }
        fail(answer);
        return false;
    }

    private String next() {
        return read(terminal.readNext(id), "You have reached the bottom of the page...");
    }

    private String previous() {
        return read(terminal.readPrevious(id), "You have reached the top of the page...");
    }

    /** The record read, or null when there is none. */
    private String read(FileAnswer answer, String endMessage) {
        if (answer.normal()) {
            id = answer.record().substring(0, idWidth);
            return answer.record();
        }
        reading = false;
        if (answer.response() == FileAnswer.END_OF_FILE) {
            say(endMessage);
        } else {
            fail(answer);
        }
        return null;
    }

    private void fail(FileAnswer answer) {
        terminal.logFailure(answer);
        say(failureMessage);
    }

    private void say(String news) {
        message = news;
        showAgain();
    }
}
