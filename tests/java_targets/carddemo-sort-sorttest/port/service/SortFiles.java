package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.batch.CobolFiles;
import com.gitgalaxy.modernized.batch.DatasetResolver;
import com.gitgalaxy.modernized.batch.Dd;
import java.io.IOException;
import java.io.OutputStream;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Iterator;
import java.util.List;

/**
 * The step's two sequential datasets, SORTIN (read in order, fixed 350-byte records) and SORTOUT. Each operation goes
 * through {@link CobolFiles} once and returns its two-character FILE STATUS, so the harness can inject a status
 * on any of them.
 */
final class SortFiles {

    static final String INPUT = "SORTIN";
    static final String OUTPUT = "SORTOUT";

    private final CobolFiles files;
    private final DatasetResolver datasets;
    private final List<Dd> dds;
    private Iterator<byte[]> cursor;
    private OutputStream out;

    /** A READ's status and, when it is "00", the record. */
    record Read(String status, byte[] record) {
    }

    SortFiles(CobolFiles files, DatasetResolver datasets, List<Dd> dds) {
        this.files = files;
        this.datasets = datasets;
        this.dds = dds;
    }

    String openInput() {
        Path path = path(INPUT);
        String status = files.open(INPUT, path, true);
        if (status.startsWith("0")) {
            cursor = records(path).iterator();
        }
        return status;
    }

    Read next() {
        CobolFiles.Read<byte[]> r = files.readNext(INPUT, cursor != null ? cursor : Collections.<byte[]>emptyIterator());
        return new Read(r.status(), r.record());
    }

    String closeInput() {
        return files.close(INPUT);
    }

    String openOutput() {
        Path path = path(OUTPUT);
        String status = files.open(OUTPUT, path, false);
        if (status.startsWith("0") && path != null) {
            try {
                if (path.getParent() != null) {
                    Files.createDirectories(path.getParent());
                }
                out = Files.newOutputStream(path);
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        }
        return status;
    }

    String write(byte[] record) {
        return files.write(OUTPUT, () -> {
            if (out != null) {
                out.write(record);
            }
        });
    }

    String closeOutput() {
        return files.close(OUTPUT, () -> {
            if (out != null) {
                out.close();
                out = null;
            }
        });
    }

    private Path path(String dd) {
        return datasets.path(dds.stream().filter(d -> dd.equals(d.name())).findFirst().orElse(null));
    }

    private static List<byte[]> records(Path path) {
        try {
            byte[] all = Files.readAllBytes(path);
            List<byte[]> records = new ArrayList<>();
            for (int i = 0; i + SortRecords.LENGTH <= all.length; i += SortRecords.LENGTH) {
                records.add(Arrays.copyOfRange(all, i, i + SortRecords.LENGTH));
            }
            return records;
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }
}
