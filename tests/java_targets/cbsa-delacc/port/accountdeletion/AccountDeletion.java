package com.gitgalaxy.modernized.accountdeletion;

import com.gitgalaxy.modernized.bank.SqlAnswer;
import com.gitgalaxy.modernized.dto.db2.AccountRow;

/** Deletes one account and records the deletion as a transaction. */
public final class AccountDeletion {

    /** The tables the deletion works on. */
    public interface Ledger {
        SqlAnswer<AccountRow> find(String number);

        /** Answers the SQLCODE. */
        int delete(String number);

        /** Stores the transaction; when it cannot, the task ends and the deletion is undone. */
        void record(AccountRow deleted);

        /** Ends the task. */
        void cannotRead(String number, int sqlCode);
    }

    public enum Result {
        DELETED, NOT_FOUND, NOT_DELETED
    }

    private final Ledger ledger;

    public AccountDeletion(Ledger ledger) {
        this.ledger = ledger;
    }

    public Result delete(String number) {
        SqlAnswer<AccountRow> found = ledger.find(number);
        if (found.isNoRow()) {
            return Result.NOT_FOUND;
        }
        if (!found.isNormal()) {
            ledger.cannotRead(number, found.code());
        }
        if (ledger.delete(number) != 0) {
            return Result.NOT_DELETED;
        }
        ledger.record(found.row());
        return Result.DELETED;
    }
}
