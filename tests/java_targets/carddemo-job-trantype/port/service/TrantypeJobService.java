package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.vsam.KsdsReload;
import com.gitgalaxy.modernized.vsam.RecordStore;
import org.springframework.stereotype.Service;

/**
 * CardDemo job TRANTYPE: reloads the transaction type cluster from its flat file. The JCL's three IDCAMS steps have
 * no COND, so each runs whatever the one before answered.
 *
 * <p>Target design (proto/java-like, tests/java_targets/carddemo-job-trantype): written by hand from the JCL and
 * compared with GitGalaxy's IDCAMS model on the same control cards.
 */
@Service
public class TrantypeJobService {

    /** KEYS(2 0), RECORDSIZE(60 60). */
    static final KsdsReload.Definition TRANSACTION_TYPES = new KsdsReload.Definition(
            "AWS.M2.CARDDEMO.TRANTYPE.VSAM.KSDS", "AWS.M2.CARDDEMO.TRANTYPE.PS", 60, 2, 0);

    /** The condition codes of STEP05, STEP10 and STEP15. */
    public record Result(int delete, int define, int load) {
    }

    private final KsdsReload reload;

    public TrantypeJobService(RecordStore store) {
        this.reload = new KsdsReload(store);
    }

    public Result run() {
        int deleted = reload.delete(TRANSACTION_TYPES);
        int defined = reload.define(TRANSACTION_TYPES);
        int loaded = reload.load(TRANSACTION_TYPES);
        return new Result(deleted, defined, loaded);
    }
}
