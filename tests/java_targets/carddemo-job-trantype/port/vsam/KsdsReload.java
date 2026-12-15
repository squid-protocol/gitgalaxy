package com.gitgalaxy.modernized.vsam;

import java.util.Arrays;
import java.util.List;

/**
 * The three steps by which a CardDemo reload job refreshes a key-sequenced cluster from a flat file: delete it,
 * define it again, copy the file into it. Each step answers its condition code.
 *
 * <p>Nothing is repaired on the way in: a source that is empty, out of key order or holds a key twice is refused,
 * and so is a load into a cluster that already has records. Those outcomes are not modelled, so this class does not
 * guess them; it never sorts or drops a record.
 *
 * <p>Target design (proto/java-like, tests/java_targets/carddemo-job-trantype): written by hand from the JCL and
 * compared with GitGalaxy's IDCAMS model on the same control cards.
 */
public final class KsdsReload {

    /** DEFINE of a name that is already in the catalog. */
    static final int ALREADY_DEFINED = 12;

    /** A cluster and the flat file it is loaded from: DEFINE CLUSTER's KEYS and RECORDSIZE. */
    public record Definition(String cluster, String source, int recordLength, int keyLength, int keyOffset) {
    }

    /** An outcome that is not modelled. */
    public static final class Refused extends IllegalStateException {
        Refused(String why) {
            super(why);
        }
    }

    private final RecordStore store;

    public KsdsReload(RecordStore store) {
        this.store = store;
    }

    /** DELETE ... CLUSTER then SET MAXCC = 0: a cluster that is not there is no failure. */
    public int delete(Definition d) {
        store.delete(d.cluster());
        return 0;
    }

    /** DEFINE CLUSTER INDEXED: an empty cluster. */
    public int define(Definition d) {
        if (store.exists(d.cluster())) {
            return ALREADY_DEFINED;
        }
        store.write(d.cluster(), List.of());
        return 0;
    }

    /** REPRO INFILE OUTFILE: the source's records, which must already be in ascending unique key order. */
    public int load(Definition d) {
        if (!store.exists(d.cluster())) {
            throw new Refused(d.cluster() + " is not in the catalog");
        }
        if (!store.read(d.cluster(), d.recordLength()).isEmpty()) {
            throw new Refused("REPRO onto a non-empty KSDS");
        }
        List<byte[]> records = store.read(d.source(), d.recordLength());
        if (records.isEmpty()) {
            throw new Refused("REPRO of zero records");
        }
        for (int i = 1; i < records.size(); i++) {
            if (compareKeys(d, records.get(i - 1), records.get(i)) >= 0) {
                throw new Refused("source out of key order or with a duplicate key at record " + (i + 1));
            }
        }
        store.write(d.cluster(), records);
        return 0;
    }

    private static int compareKeys(Definition d, byte[] left, byte[] right) {
        int from = d.keyOffset();
        int to = from + d.keyLength();
        return Arrays.compareUnsigned(left, from, to, right, from, to);
    }
}
