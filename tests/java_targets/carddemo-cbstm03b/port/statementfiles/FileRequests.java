package com.gitgalaxy.modernized.statementfiles;

import com.gitgalaxy.modernized.batchjob.BatchFile;
import com.gitgalaxy.modernized.batchjob.Text;

import java.util.HashMap;
import java.util.Map;
import java.util.Optional;
import java.util.function.UnaryOperator;

/**
 * Carries out file requests that come one call at a time: a file name, a one-letter operation and, to read by key, a key.
 * A file stays open, and keeps its place, from one request to the next.
 */
public final class FileRequests {

    /** To read by key: the key is the first {@code keyLength} characters of {@code key}. */
    public record Request(String file, String operation, String key, int keyLength) {
    }

    /** {@code record} is null when nothing was read. */
    public record Answer(String status, String record) {
    }

    private static final String OPEN = "O";
    private static final String CLOSE = "C";
    private static final String READ_NEXT = "R";
    private static final String READ_BY_KEY = "K";

    private static final String NEVER_USED = "  ";
    private static final int CUSTOMER_KEY_LENGTH = 9;
    private static final int ACCOUNT_KEY_LENGTH = 11;

    private final StatementFiles files;
    private final Map<String, String> lastStatus = new HashMap<>();

    public FileRequests(StatementFiles files) {
        this.files = files;
    }

    /** Empty when the file is not one of the four. */
    public Optional<Answer> answer(Request request) {
        return switch (request.file()) {
            case StatementFiles.TRANSACTIONS -> Optional.of(inOrder(request, files.transactions));
            case StatementFiles.CROSS_REFERENCES -> Optional.of(inOrder(request, files.crossReferences));
            case StatementFiles.CUSTOMERS -> Optional.of(byKey(request, files.customers, FileRequests::customerKey));
            case StatementFiles.ACCOUNTS -> Optional.of(byKey(request, files.accounts, FileRequests::accountKey));
            default -> Optional.empty();
        };
    }

    private Answer inOrder(Request request, BatchFile file) {
        if (READ_NEXT.equals(request.operation())) {
            String record = file.next();
            return done(request, file, record);
        }
        return openOrClose(request, file);
    }

    private Answer byKey(Request request, BatchFile file, UnaryOperator<String> asFileKey) {
        if (READ_BY_KEY.equals(request.operation())) {
            String record = file.find(asFileKey.apply(request.key().substring(0, request.keyLength())));
            return done(request, file, record);
        }
        return openOrClose(request, file);
    }

    /** An operation the file does not have does nothing, and answers with the status of the file's last one. */
    private Answer openOrClose(Request request, BatchFile file) {
        return switch (request.operation()) {
            case OPEN -> done(request, file.openInput(), null);
            case CLOSE -> done(request, file.close(), null);
            default -> new Answer(lastStatus.getOrDefault(request.file(), NEVER_USED), null);
        };
    }

    private Answer done(Request request, BatchFile file, String record) {
        lastStatus.put(request.file(), file.status());
        return new Answer(file.status(), record);
    }

    /** The customer key is text: a short one is padded with spaces, so it finds nothing. */
    private static String customerKey(String key) {
        return Text.fit(key, CUSTOMER_KEY_LENGTH);
    }

    /** The account key is a number: a short one gets leading zeros, a long one loses its first digits. */
    private static String accountKey(String key) {
        String digits = "0".repeat(ACCOUNT_KEY_LENGTH) + key.replace(" ", "");
        return digits.substring(digits.length() - ACCOUNT_KEY_LENGTH);
    }
}
