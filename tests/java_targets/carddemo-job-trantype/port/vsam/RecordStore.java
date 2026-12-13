package com.gitgalaxy.modernized.vsam;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * The datasets a reload job touches, by dataset name: the flat input and the key-sequenced cluster. Records are
 * fixed-length byte arrays and are never converted.
 *
 * <p>Target design (proto/java-like, tests/java_targets/carddemo-job-trantype): written by hand from the JCL and
 * compared with GitGalaxy's IDCAMS model on the same control cards.
 */
public interface RecordStore {

    boolean exists(String dataset);

    /** The dataset's records, in stored order. */
    List<byte[]> read(String dataset, int recordLength);

    /** Creates the dataset or replaces its records. */
    void write(String dataset, List<byte[]> records);

    void delete(String dataset);

    /** One file per dataset, named for it, in one directory: the records back to back. */
    final class InDirectory implements RecordStore {

        private final Path root;

        public InDirectory(Path root) {
            this.root = root;
        }

        @Override
        public boolean exists(String dataset) {
            return Files.exists(root.resolve(dataset));
        }

        @Override
        public List<byte[]> read(String dataset, int recordLength) {
            try {
                byte[] all = Files.readAllBytes(root.resolve(dataset));
                if (all.length % recordLength != 0) {
                    throw new IllegalStateException(dataset + " is not records of " + recordLength + " bytes");
                }
                List<byte[]> records = new ArrayList<>();
                for (int at = 0; at < all.length; at += recordLength) {
                    records.add(Arrays.copyOfRange(all, at, at + recordLength));
                }
                return records;
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        }

        @Override
        public void write(String dataset, List<byte[]> records) {
            try (var out = Files.newOutputStream(root.resolve(dataset))) {
                for (byte[] record : records) {
                    out.write(record);
                }
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        }

        @Override
        public void delete(String dataset) {
            try {
                Files.deleteIfExists(root.resolve(dataset));
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        }
    }
}
