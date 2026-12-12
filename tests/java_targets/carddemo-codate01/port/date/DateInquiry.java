package com.gitgalaxy.modernized.date;

/**
 * The date inquiry: a triggered task that answers every message on its request queue with the system date and time,
 * until the queue stays empty. What a request says is never looked at, and every answer goes to one fixed queue.
 *
 * <p>No runtime types: the region (CICS and MQ) is behind {@link Region}. One instance serves one task.
 */
public final class DateInquiry {

    public static final String REPLY_QUEUE = "CARD.DEMO.REPLY.DATE";
    public static final String ERROR_QUEUE = "CARD.DEMO.ERROR";

    private static final int OPEN_INPUT_SHARED = 2;
    private static final int OPEN_OUTPUT = 16;
    private static final int OPEN_SAVE_ALL_CONTEXT = 128;
    private static final int OPEN_PASS_ALL_CONTEXT = 512;
    private static final int OPEN_FAIL_IF_QUIESCING = 8192;
    private static final int NO_MESSAGE_AVAILABLE = 2033;

    /** GnuCOBOL stops a run at this many PERFORMs inside one another. */
    private static final int STACK_LIMIT = 255;

    /** What the task asks of CICS and MQ, one method per command or call. */
    public interface Region {

        /** The trigger message the task was started with: the request queue's name. */
        Trigger retrieve();

        Opened open(String queue, int options);

        /** The next message, waiting five seconds for one. */
        Message get(int handle);

        /** An answer, marked with the request's message and correlation ids. */
        Completion putReply(int handle, String text, byte[] messageId, byte[] correlationId);

        /** A message on the error queue. */
        Completion putError(int handle, String text);

        Completion close(int handle);

        void syncpoint();

        Clock now();

        void display(String line);

        /** Ends the task: never returns normally. */
        void returnToCics();
    }

    public record Completion(int code, int reason) {
        boolean ok() {
            return code == 0;
        }
    }

    public record Trigger(int response, String queue) {
    }

    public record Opened(Completion completion, int handle) {
    }

    public record Message(Completion completion, byte[] messageId, byte[] correlationId) {
    }

    /** {@code MM-DD-YYYY} and {@code HH:MM:SS}. */
    public record Clock(String date, String time) {
    }

    /** A queue that could not be closed makes the program terminate inside its own termination, without end. */
    private static final class PerformDepthExceeded extends RuntimeException {
        PerformDepthExceeded() {
            super("stack overflow, possible PERFORM depth exceeded");
        }
    }

    private final Region region;
    private final ErrorReport report = new ErrorReport();

    private String requestQueue = "";
    private String replyQueue = "";
    private int requestHandle;
    private int replyHandle;
    private int errorHandle;
    private boolean requestOpen;
    private boolean replyOpen;
    private boolean errorOpen;
    private boolean drained;
    private Message request;
    private int depth = 1;

    public DateInquiry(Region region) {
        this.region = region;
    }

    public void run() {
        perform(this::openErrorQueue);
        readTrigger();
        perform(this::openRequestQueue);
        perform(this::openReplyQueue);
        perform(this::answerNext);
        while (!drained) {
            perform(this::commitAndAnswerNext);
        }
        perform(this::terminate);
    }

    /** A source PERFORM: counted, because the limit decides how often a failing close is retried. */
    private void perform(Runnable paragraph) {
        if (++depth >= STACK_LIMIT) {
            throw new PerformDepthExceeded();
        }
        paragraph.run();
        depth--;
    }

    private void readTrigger() {
        Trigger trigger = region.retrieve();
        if (trigger.response() == 0) {
            requestQueue = trigger.queue();
            replyQueue = REPLY_QUEUE;
        } else {
            report.step("CICS RETRIEVE");
            // the source moves RESP2 onto itself, so the second number is always zero
            report.message(String.format("RESP: %08d%08dEND", trigger.response(), 0));
            perform(this::sendError);
            perform(this::terminate);
        }
    }

    private void openErrorQueue() {
        Opened opened = region.open(ERROR_QUEUE, OPEN_OUTPUT + OPEN_PASS_ALL_CONTEXT + OPEN_FAIL_IF_QUIESCING);
        report.outcome(opened.completion());
        if (opened.completion().ok()) {
            errorHandle = opened.handle();
            errorOpen = true;
        } else {
            // nowhere to send the report: the log only
            report.failure("ERR MQOPEN ERR", ERROR_QUEUE);
            region.display(report.line());
            perform(this::terminate);
        }
    }

    private void openRequestQueue() {
        Opened opened = region.open(requestQueue,
                OPEN_INPUT_SHARED + OPEN_SAVE_ALL_CONTEXT + OPEN_FAIL_IF_QUIESCING);
        report.outcome(opened.completion());
        if (opened.completion().ok()) {
            requestHandle = opened.handle();
            requestOpen = true;
        } else {
            abandon("INP MQOPEN ERR", requestQueue);
        }
    }

    private void openReplyQueue() {
        Opened opened = region.open(replyQueue, OPEN_OUTPUT + OPEN_PASS_ALL_CONTEXT + OPEN_FAIL_IF_QUIESCING);
        report.outcome(opened.completion());
        if (opened.completion().ok()) {
            replyHandle = opened.handle();
            replyOpen = true;
        } else {
            abandon("OUT MQOPEN ERR", replyQueue);
        }
    }

    private void commitAndAnswerNext() {
        region.syncpoint();
        perform(this::answerNext);
    }

    private void answerNext() {
        Message message = region.get(requestHandle);
        if (message.completion().ok()) {
            report.outcome(message.completion());
            request = message;
            perform(this::replyWithDate);
        } else if (message.completion().reason() == NO_MESSAGE_AVAILABLE) {
            drained = true;
        } else {
            report.outcome(message.completion());
            abandon("INP MQGET ERR:", requestQueue);
        }
    }

    private void replyWithDate() {
        Clock clock = region.now();
        String text = "SYSTEM DATE : " + clock.date() + "SYSTEM TIME : " + clock.time();
        perform(() -> putReply(text));
    }

    private void putReply(String text) {
        Completion put = region.putReply(replyHandle, text, request.messageId(), request.correlationId());
        report.outcome(put);
        if (!put.ok()) {
            abandon("MQPUT ERR", replyQueue);
        }
    }

    /** Reports a failure to the error queue and ends the task. */
    private void abandon(String what, String queue) {
        report.failure(what, queue);
        perform(this::sendError);
        perform(this::terminate);
    }

    private void sendError() {
        Completion put = region.putError(errorHandle, report.line());
        report.outcome(put);
        if (!put.ok()) {
            report.failure("MQPUT ERR", ERROR_QUEUE);
            region.display(report.line());
            perform(this::terminate);
        }
    }

    /** Closes what was opened and ends the task. The open flags are never cleared. */
    private void terminate() {
        if (requestOpen) {
            perform(this::closeRequestQueue);
        }
        if (replyOpen) {
            perform(this::closeReplyQueue);
        }
        if (errorOpen) {
            perform(this::closeErrorQueue);
        }
        region.returnToCics();
    }

    private void closeRequestQueue() {
        Completion closed = region.close(requestHandle);
        report.outcome(closed);
        if (!closed.ok()) {
            report.failure("MQCLOSE ERR", requestQueue);
            perform(this::terminate);
        }
    }

    private void closeReplyQueue() {
        Completion closed = region.close(replyHandle);
        report.outcome(closed);
        if (!closed.ok()) {
            // the source names the request queue here
            report.failure("MQCLOSE ERR", requestQueue);
            perform(this::terminate);
        }
    }

    private void closeErrorQueue() {
        Completion closed = region.close(errorHandle);
        report.outcome(closed);
        if (!closed.ok()) {
            abandon("MQCLOSE ERR", ERROR_QUEUE);
        }
    }
}
