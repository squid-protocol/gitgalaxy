package com.gitgalaxy.modernized.batchjob;

import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.batch.DetFiles;

import java.util.Arrays;

/** One file of a batch step, its records as text. Every operation leaves its two-character FILE STATUS in {@link #status}. */
public final class BatchFile {

    public static final String OK = "00";
    public static final String END = "10";
    public static final String NOT_FOUND = "23";

    private final DetFiles.DetFile file;
    private final Storage area;
    private final boolean variable;
    private String status = OK;

    BatchFile(DetFiles.DetFile file, Storage area) {
        this(file, area, false);
    }

    /** {@code variable}: a record is written at its own length instead of the file's. */
    BatchFile(DetFiles.DetFile file, Storage area, boolean variable) {
        this.file = file;
        this.area = area;
        this.variable = variable;
    }

    public String status() {
        return status;
    }

    public boolean ok() {
        return OK.equals(status);
    }

    /** True when no record has the key, or one already has it (COBOL's INVALID KEY). */
    public boolean invalidKey() {
        return status.startsWith("2");
    }

    public BatchFile openInput() {
        status = file.open("INPUT");
        return this;
    }

    public BatchFile openOutput() {
        status = file.open("OUTPUT");
        return this;
    }

    public BatchFile openUpdate() {
        status = file.open("I-O");
        return this;
    }

    public BatchFile close() {
        status = file.close();
        return this;
    }

    /** The next record, or null when there is none ({@link #status} says why). */
    public String next() {
        status = file.readNext();
        return record();
    }

    /** The record whose key, which starts at {@code offset}, is {@code key}; null when there is none. */
    public String find(int offset, String key) {
        byte[] bytes = key.getBytes(BatchStep.CHARSET);
        System.arraycopy(bytes, 0, area.bytes, offset, bytes.length);
        status = file.readKey(offset, bytes.length);
        return record();
    }

    public String find(String key) {
        return find(0, key);
    }

    public BatchFile write(String record) {
        put(record);
        status = file.write(variable ? record.length() : area.bytes.length);
        return this;
    }

    /** Replaces the record with the same key. */
    public BatchFile rewrite(String record) {
        put(record);
        status = file.rewrite(area.bytes.length);
        return this;
    }

    private String record() {
        return status.startsWith("0") ? new String(area.bytes, BatchStep.CHARSET) : null;
    }

    private void put(String record) {
        byte[] bytes = record.getBytes(BatchStep.CHARSET);
        Arrays.fill(area.bytes, " ".getBytes(BatchStep.CHARSET)[0]);
        System.arraycopy(bytes, 0, area.bytes, 0, Math.min(bytes.length, area.bytes.length));
    }
}
