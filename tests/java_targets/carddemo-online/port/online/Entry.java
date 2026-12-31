package com.gitgalaxy.modernized.online;

import com.gitgalaxy.modernized.cics.CicsTask;

import java.util.function.Consumer;

/** Runs one screen program for a caller that holds the COMMAREA as an object instead of a CICS task. */
public final class Entry {

    private final String program;
    private final Consumer<CicsTask> runTask;
    private byte[] lastAnswer;
    private byte[] lastLink;

    public Entry(String program, Consumer<CicsTask> runTask) {
        this.program = program;
        this.runTask = runTask;
    }

    /**
     * Starts {@code transid} with {@code request}; answers what the task passes to the next one: the session, or the
     * bytes of a COMMAREA longer than it.
     */
    public Object transaction(String transid, Object request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.transaction(transid, request);
        region.run(task, program, runTask);
        return task.returned(Object.class);
    }

    public Object transaction(String transid, Object request, byte[] area) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.transaction(transid, request, area);
        region.run(task, program, runTask);
        lastAnswer = task.returnedBytes();
        return task.returned(Object.class);
    }

    /** LINKs to the program; {@code request} holds what it left. */
    public <T> T link(T request) {
        CicsTask.Region region = CicsTask.region();
        region.run(region.linked(program, request), program, runTask);
        return request;
    }

    public <T> T link(T request, byte[] area) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(program, request, area);
        region.run(task, program, runTask);
        byte[] left = task.linkAreaView();
        lastLink = task.linkAreaTaken() && left != null ? left.clone() : null;
        return request;
    }

    /** The bytes the last {@code transaction} with bytes passed on (null: none). */
    public byte[] lastAnswerBytes() {
        return lastAnswer == null ? null : lastAnswer.clone();
    }

    /** The bytes the last {@code link} with bytes left in the COMMAREA (null: none). */
    public byte[] lastLinkBytes() {
        return lastLink == null ? null : lastLink.clone();
    }
}
