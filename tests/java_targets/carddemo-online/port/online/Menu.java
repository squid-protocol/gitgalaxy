package com.gitgalaxy.modernized.online;

import java.util.List;
import java.util.stream.IntStream;

/** The rules of a menu: numbered options, each of which hands the user over to another program. */
public class Menu implements Conversation {

    static final String SIGN_ON = "COSGN00C";

    public record Option(String name, String program) { }

    /** What a menu needs from outside. */
    public interface Terminal {

        /** The two characters of the option field. */
        String typedOption();

        /** Puts the option number, as it was understood, back in its field. */
        void echoOption(String number);

        /** Shows the menu with {@code message}. */
        void show(List<String> options, String message);

        /** The same, with the message in {@code colour}. */
        void show(List<String> options, String message, char colour);

        /**
         * Hands over to {@code program}, with {@code session} or, when that is null, with nothing. Comes back only
         * when the program is not installed and this menu has an answer to that.
         */
        void start(String program, Session session);
    }

    final String transaction;
    private final String program;
    private final List<Option> options;
    private final Terminal terminal;

    public Menu(String transaction, String program, List<Option> options, Terminal terminal) {
        this.transaction = transaction;
        this.program = program;
        this.options = options;
        this.terminal = terminal;
    }

    @Override
    public final void open(Session session) {
        show("");
    }

    @Override
    public final void turn(Session session, String key) {
        switch (key) {
            case "ENTER" -> choose(session);
            case "PF3" -> signOn(session);
            default -> show(Messages.INVALID_KEY);
        }
    }

    /** Goes to the sign-on, which starts afresh: it is not told about the session. */
    final void signOn(Session session) {
        session.toProgram = SIGN_ON;
        terminal.start(SIGN_ON, null);
        showNotInstalled();
    }

    private void choose(Session session) {
        int number = optionNumber(terminal.typedOption());
        terminal.echoOption(Text.digits(number, 2));
        if (number == 0 || number > options.size()) {
            show("Please enter a valid option number...");
        } else {
            start(options.get(number - 1), session);
        }
    }

    /** Anything that is not a number counts as 0. */
    private static int optionNumber(String typed) {
        String digits = typed.strip();
        return digits.matches("[0-9]+") ? Integer.parseInt(digits) : 0;
    }

    protected void start(Option option, Session session) {
        session.fromTransaction = transaction;
        session.fromProgram = program;
        session.firstEntry();
        terminal.start(option.program(), session);
        showNotInstalled();
    }

    private void showNotInstalled() {
        show("This option is not installed ...", Screen.GREEN);
    }

    private void show(String message) {
        terminal.show(lines(), message);
    }

    protected final void show(String message, char colour) {
        terminal.show(lines(), message, colour);
    }

    private List<String> lines() {
        return IntStream.range(0, options.size())
                .mapToObj(i -> Text.digits(i + 1L, 2) + ". " + options.get(i).name()).toList();
    }
}
