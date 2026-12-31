package com.gitgalaxy.modernized.reportrequest;

import com.gitgalaxy.modernized.online.Conversation;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.Messages;
import com.gitgalaxy.modernized.online.Rejection;
import com.gitgalaxy.modernized.online.Screen;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.Text;

import java.time.LocalDate;
import java.time.temporal.TemporalAdjusters;

/** Asks for a report of the transactions of a month, a year or a period, and submits the job that prints it. */
public final class ReportRequest implements Conversation {

    public static final String TRANSACTION = "CR00";
    public static final String PROGRAM = "CORPT00C";
    private static final String MAIN_MENU = "COMEN01C";
    private static final String MONTHLY = "MONTHLY";
    private static final String CONFIRMATION = "CONFIRM";

    /** What the request needs from outside. */
    public interface Terminal {

        boolean isMonthlyChosen();

        boolean isYearlyChosen();

        boolean isCustomChosen();

        EnteredDate typedStart();

        EnteredDate typedEnd();

        String typedConfirmation();

        void fillInPeriod(EnteredDate start, EnteredDate end);

        void clearFields();

        /** Shows the screen with {@code message}, the cursor at {@code cursor}. */
        void show(String message, String cursor);

        /** The same, with the message in {@code colour}. */
        void show(String message, String cursor, char colour);

        LocalDate today();

        /** Whether {@code date}, as {@code YYYY-MM-DD}, exists. */
        boolean isDate(String date);

        /** Passes one line of a job to the system that runs it. */
        FileAnswer submit(String line);

        void log(String line);

        void logFailure(FileAnswer answer);

        void leaveTo(String program, Session session);
    }

    private final Terminal terminal;

    public ReportRequest(Terminal terminal) {
        this.terminal = terminal;
    }

    @Override
    public void open(Session session) {
        terminal.show("", MONTHLY);
    }

    @Override
    public void turn(Session session, String key) {
        switch (key) {
            case "ENTER" -> {
                terminal.log("PROCESS ENTER KEY");
                try {
                    request();
                } catch (Rejection rejection) {
                    terminal.show(rejection.getMessage(), rejection.field);
                }
            }
            case "PF3" -> terminal.leaveTo(MAIN_MENU, session);
            default -> terminal.show(Messages.INVALID_KEY, MONTHLY);
        }
    }

    private void request() {
        LocalDate today = terminal.today();
        if (terminal.isMonthlyChosen()) {
            submit("Monthly", today.withDayOfMonth(1).toString(),
                    today.with(TemporalAdjusters.lastDayOfMonth()).toString());
        } else if (terminal.isYearlyChosen()) {
            submit("Yearly", today.with(TemporalAdjusters.firstDayOfYear()).toString(),
                    today.with(TemporalAdjusters.lastDayOfYear()).toString());
        } else if (terminal.isCustomChosen()) {
            requestPeriod();
        } else {
            throw new Rejection("Select a report type to print report...", MONTHLY);
        }
    }

    private void requestPeriod() {
        requireEntered(terminal.typedStart(), "Start Date", "SDT");
        requireEntered(terminal.typedEnd(), "End Date", "EDT");
        EnteredDate start = terminal.typedStart().normalized();
        EnteredDate end = terminal.typedEnd().normalized();
        terminal.fillInPeriod(start, end);
        requireInRange(start, "Start Date", "SDT");
        requireInRange(end, "End Date", "EDT");
        requireDate(start, "Start Date", "SDT");
        requireDate(end, "End Date", "EDT");
        submit("Custom", start.iso(), end.iso());
    }

    private static void requireEntered(EnteredDate date, String name, String field) {
        requireEntered(date.month(), name + " - Month", field + "MM");
        requireEntered(date.day(), name + " - Day", field + "DD");
        requireEntered(date.year(), name + " - Year", field + "YYYY");
    }

    private static void requireEntered(String value, String name, String field) {
        if (Text.isEmpty(value)) {
            throw new Rejection(name + " can NOT be empty...", field);
        }
    }

    private static void requireInRange(EnteredDate date, String name, String field) {
        if (date.month().compareTo("12") > 0) {
            throw new Rejection(name + " - Not a valid Month...", field + "MM");
        }
        if (date.day().compareTo("31") > 0) {
            throw new Rejection(name + " - Not a valid Day...", field + "DD");
        }
    }

    private void requireDate(EnteredDate date, String name, String field) {
        if (!terminal.isDate(date.iso())) {
            throw new Rejection(name + " - Not a valid date...", field + "MM");
        }
    }

    private void submit(String report, String start, String end) {
        String confirmation = terminal.typedConfirmation();
        switch (confirmation) {
            case " ", "\0" -> throw new Rejection("Please confirm to print the " + report + " report...", CONFIRMATION);
            case "Y", "y" -> {
                for (String line : ReportJob.lines(start, end)) {
                    submitLine(line);
                }
                terminal.clearFields();
                terminal.show(report + " report submitted for printing ...", MONTHLY, Screen.GREEN);
            }
            case "N", "n" -> {
                terminal.clearFields();
                terminal.show("", MONTHLY);
            }
            default -> throw new Rejection("\"" + confirmation + "\" is not a valid value to confirm...",
                    CONFIRMATION);
        }
    }

    private void submitLine(String line) {
        FileAnswer answer = terminal.submit(line);
        if (!answer.normal()) {
            terminal.logFailure(answer);
            throw new Rejection("Unable to Write TDQ (JOBS)...", MONTHLY);
        }
    }
}
