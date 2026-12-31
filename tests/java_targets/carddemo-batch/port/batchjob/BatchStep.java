package com.gitgalaxy.modernized.batchjob;

import com.gitgalaxy.modernized.batch.CobolAbend;
import com.gitgalaxy.modernized.batch.CobolFiles;
import com.gitgalaxy.modernized.batch.DatasetResolver;
import com.gitgalaxy.modernized.batch.Dd;
import com.gitgalaxy.modernized.batch.Sysout;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.batch.DetFiles;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;

import java.nio.charset.Charset;
import java.util.List;
import java.util.function.Consumer;

/** One run of a CardDemo batch step: its files, its listing, and how it stops when a file operation fails. */
public final class BatchStep {

    public static final Charset CHARSET = Cobol.recordCharset(CobolRecords.charset());
    private static final int ABEND_CODE = 999;

    private final String program;
    private final CobolFiles files;
    private final DatasetResolver datasets;
    private final List<Dd> dds;

    public BatchStep(String program, CobolFiles files, DatasetResolver datasets, List<Dd> dds) {
        this.program = program;
        this.files = files;
        this.datasets = datasets;
        this.dds = dds;
    }

    /** Runs {@code body} between the program's first and last lines. */
    public void run(Consumer<BatchStep> body) {
        print("START OF EXECUTION OF PROGRAM " + program);
        body.accept(this);
        print("END OF EXECUTION OF PROGRAM " + program);
    }

    /** One line of the listing. */
    public void print(String line) {
        Sysout.display(line);
    }

    /** A sequential dataset of {@code length}-byte records. */
    public BatchFile sequential(String dd, int length) {
        Storage area = new Storage(length);
        return new BatchFile(new DetFiles.Sequential(files, dd, () -> datasets.path(allocation(dd)), area, 0, length), area);
    }

    /** A sequential dataset whose records are {@code shortest} to {@code longest} bytes long. */
    public BatchFile variable(String dd, int shortest, int longest) {
        Storage area = new Storage(longest);
        return new BatchFile(new DetFiles.VarSequential(files, dd, () -> datasets.path(allocation(dd)), area, 0,
                shortest, longest), area, true);
    }

    /** A keyed file read in key order. */
    public <E> BatchFile keyedInOrder(String dd, Master<E> master) {
        Storage area = new Storage(master.length());
        return new BatchFile(master.file(files, dd, area).withSequentialRewrite(), area);
    }

    /** A keyed file read by key. */
    public <E> BatchFile keyed(String dd, Master<E> master) {
        Storage area = new Storage(master.length());
        return new BatchFile(master.file(files, dd, area), area);
    }

    private Dd allocation(String dd) {
        return dds.stream().filter(d -> dd.equals(d.name())).findFirst().orElse(null);
    }

    /** Stops the step with {@code message} unless the file's last operation worked. */
    public void require(BatchFile file, String message) {
        if (!file.ok()) {
            throw stop(message, file.status());
        }
    }

    /** The next record, or null at the end of the file; any other answer stops the step with {@code message}. */
    public String next(BatchFile file, String message) {
        String record = file.next();
        if (!BatchFile.END.equals(file.status())) {
            require(file, message);
        }
        return record;
    }

    /** Prints the reason and the file status; throw what this returns. */
    public CobolAbend stop(String message, String status) {
        print(message);
        print("FILE STATUS IS: NNNN" + fourDigits(status));
        print("ABENDING PROGRAM");
        return CobolAbend.user(ABEND_CODE, "CEE3ABD");
    }

    /** {@code 35} is 0035; a status that is not two digits, or starts with 9, shows its second byte's value instead. */
    private static String fourDigits(String status) {
        boolean digits = status.chars().allMatch(c -> c >= '0' && c <= '9');
        if (digits && status.charAt(0) != '9') {
            return "00" + status;
        }
        return status.charAt(0) + String.format("%03d", status.substring(1, 2).getBytes(CHARSET)[0] & 0xff);
    }
}
