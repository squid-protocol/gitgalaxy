package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.batch.CobolFiles;
import com.gitgalaxy.modernized.batch.DatasetResolver;
import com.gitgalaxy.modernized.batch.Dd;
import com.gitgalaxy.modernized.repository.vsam.AccountRecordRepository;
import java.io.IOException;
import java.io.OutputStream;
import java.io.UncheckedIOException;
import java.nio.charset.Charset;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Comparator;
import java.util.Iterator;
import java.util.List;

/**
 * The job's files: the account master (a KSDS kept in a repository, read in key order) and the three sequential
 * extracts. Every operation goes through {@link CobolFiles} once, as the COBOL's I/O statement does, and returns
 * its two-character FILE STATUS. The extracts are never closed by the job: {@link #close()} only releases them.
 */
final class ReadacctFiles implements AutoCloseable {

    static final String ACCOUNTS = "ACCTFILE";
    static final String SNAPSHOTS = "OUTFILE";
    static final String BALANCES = "ARRYFILE";
    static final String ROWS = "VBRCFILE";

    private static final Charset EBCDIC = Charset.forName("IBM037");

    private final CobolFiles files;
    private final DatasetResolver datasets;
    private final List<Dd> dds;
    private final AccountRecordRepository accounts;
    private final Charset cs;
    private Iterator<byte[]> cursor;
    private final OutputStream[] outs = new OutputStream[3];

    /** A READ's status and, when it is "00", the record. */
    record Read(String status, byte[] record) {
    }

    ReadacctFiles(CobolFiles files, DatasetResolver datasets, List<Dd> dds, AccountRecordRepository accounts,
            Charset cs) {
        this.files = files;
        this.datasets = datasets;
        this.dds = dds;
        this.accounts = accounts;
        this.cs = cs;
    }

    String openAccounts() {
        String status = files.open(ACCOUNTS);
        if (status.startsWith("0")) {
            cursor = accounts.findAll().stream()
                    .map(e -> Arrays.copyOf(e.toRecord(cs), ReadacctRecords.ACCOUNT_LENGTH))
                    .sorted(Comparator.comparing(this::ebcdicKey, Arrays::compareUnsigned))
                    .iterator();
        }
        return status;
    }

    /** The next account in key order; "10" past the last. */
    Read nextAccount() {
        CobolFiles.Read<byte[]> r = files.readNext(ACCOUNTS, cursor);
        return new Read(r.status(), r.record());
    }

    String closeAccounts() {
        return files.close(ACCOUNTS);
    }

    String openSnapshots() {
        return openOutput(0, SNAPSHOTS);
    }

    String openBalances() {
        return openOutput(1, BALANCES);
    }

    String openRows() {
        return openOutput(2, ROWS);
    }

    String writeSnapshot(byte[] record) {
        return write(0, SNAPSHOTS, record);
    }

    String writeBalances(byte[] record) {
        return write(1, BALANCES, record);
    }

    /** A variable-length row, framed as GnuCOBOL frames one: its length as a big-endian halfword, two zero bytes. */
    String writeRow(byte[] record) {
        byte[] framed = new byte[4 + record.length];
        framed[0] = (byte) (record.length >> 8);
        framed[1] = (byte) record.length;
        System.arraycopy(record, 0, framed, 4, record.length);
        return write(2, ROWS, framed);
    }

    @Override
    public void close() {
        for (OutputStream out : outs) {
            if (out != null) {
                try {
                    out.close();
                } catch (IOException e) {
                    throw new UncheckedIOException(e);
                }
            }
        }
    }

    private String openOutput(int slot, String dd) {
        Path path = datasets.path(dds.stream().filter(d -> dd.equals(d.name())).findFirst().orElse(null));
        String status = files.open(dd, path, false);
        if (status.startsWith("0") && path != null) {
            try {
                if (path.getParent() != null) {
                    Files.createDirectories(path.getParent());
                }
                outs[slot] = Files.newOutputStream(path);
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        }
        return status;
    }

    private String write(int slot, String dd, byte[] bytes) {
        return files.write(dd, () -> {
            if (outs[slot] != null) {
                outs[slot].write(bytes);
            }
        });
    }

    /** VSAM keeps a KSDS in the EBCDIC order of its key (ACCT-ID, the first 11 bytes). */
    private byte[] ebcdicKey(byte[] record) {
        return new String(record, 0, 11, cs).getBytes(EBCDIC);
    }
}
