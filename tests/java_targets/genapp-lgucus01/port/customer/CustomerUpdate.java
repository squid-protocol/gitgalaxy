package com.gitgalaxy.modernized.customer;

/**
 * Updates a customer (LGUCDB01): the database row first, then the CUSTOMER file's copy -- always, whatever the
 * database said, so the two stores can disagree (a customer only on file stays only on file: GenApp's design).
 */
public final class CustomerUpdate {

    /** Db2's row not found. */
    static final int NOT_FOUND = 100;

    /** The CUSTOMER table: the SQLCODE of updating the customer's row. */
    public interface CustomerTable {
        int update(long customerNumber, CustomerDetails details);
    }

    /** The CUSTOMER file's copy of the request's record (LGUCVS01, reached by LINK). */
    public interface CustomerFileCopy {
        void update(UpdateRequest request);
    }

    /** Where a database failure is reported. */
    public interface Incidents {
        void databaseFailed(int sqlcode);
    }

    private final CustomerTable table;
    private final CustomerFileCopy file;
    private final Incidents incidents;

    public CustomerUpdate(CustomerTable table, CustomerFileCopy file, Incidents incidents) {
        this.table = table;
        this.file = file;
        this.incidents = incidents;
    }

    public void update(UpdateRequest request) {
        request.setReturnCode(ReturnCode.OK);
        int sqlcode = table.update(request.customerNumber(), request.details());
        if (sqlcode == NOT_FOUND) {
            request.setReturnCode(ReturnCode.NOT_IN_DATABASE);
        } else if (sqlcode != 0) {
            request.setReturnCode(ReturnCode.DATABASE_ERROR);
            incidents.databaseFailed(sqlcode);
        }
        file.update(request);
    }
}
