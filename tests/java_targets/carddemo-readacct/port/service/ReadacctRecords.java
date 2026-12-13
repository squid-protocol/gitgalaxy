package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.account.Account;
import com.gitgalaxy.modernized.account.AccountExtract.BalanceRow;
import com.gitgalaxy.modernized.account.AccountExtract.BalanceSlot;
import com.gitgalaxy.modernized.account.AccountExtract.Balances;
import com.gitgalaxy.modernized.account.AccountExtract.Snapshot;
import com.gitgalaxy.modernized.account.AccountExtract.StatusRow;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import java.math.BigDecimal;
import java.nio.charset.Charset;

/**
 * The job's record layouts (CBACT01C's FDs and CVACT01Y): the account master's 300-byte record in, the three
 * extracts' records out. Numbers are zoned decimal with an overpunched sign, except the COMP-3 cycle debits.
 */
final class ReadacctRecords {

    static final int ACCOUNT_LENGTH = 300;
    static final int SNAPSHOT_LENGTH = 107;
    static final int BALANCES_LENGTH = 110;
    static final int STATUS_ROW_LENGTH = 12;
    static final int BALANCE_ROW_LENGTH = 39;

    private final Charset cs;

    ReadacctRecords(Charset cs) {
        this.cs = cs;
    }

    /** An account master record; a numeric field holding no number is a data exception. */
    Account account(byte[] r) {
        return new Account(
                number(r, 0, 11, 0, "ACCT-ID").longValueExact(),
                text(r, 11, 1),
                number(r, 12, 12, 2, "ACCT-CURR-BAL"),
                number(r, 24, 12, 2, "ACCT-CREDIT-LIMIT"),
                number(r, 36, 12, 2, "ACCT-CASH-CREDIT-LIMIT"),
                text(r, 48, 10),
                text(r, 58, 10),
                text(r, 68, 10),
                number(r, 78, 12, 2, "ACCT-CURR-CYC-CREDIT"),
                number(r, 90, 12, 2, "ACCT-CURR-CYC-DEBIT"),
                text(r, 102, 10),
                text(r, 112, 10));
    }

    /** OUTFILE's OUT-ACCT-REC. */
    byte[] snapshot(Snapshot s) {
        byte[] r = CobolRecords.blank(SNAPSHOT_LENGTH, cs);
        CobolRecords.putZoned(r, 0, 11, 0, false, BigDecimal.valueOf(s.id()), cs);
        CobolRecords.putText(r, 11, 1, s.activeStatus(), cs);
        CobolRecords.putZoned(r, 12, 12, 2, true, s.currentBalance(), cs);
        CobolRecords.putZoned(r, 24, 12, 2, true, s.creditLimit(), cs);
        CobolRecords.putZoned(r, 36, 12, 2, true, s.cashCreditLimit(), cs);
        CobolRecords.putText(r, 48, 10, s.openDate(), cs);
        CobolRecords.putText(r, 58, 10, s.expirationDate(), cs);
        CobolRecords.putText(r, 68, 10, s.reissueDate(), cs);
        CobolRecords.putZoned(r, 78, 12, 2, true, s.cycleCredit(), cs);
        if (s.cycleDebit() != null) {  // else the column stays blank
            CobolRecords.putPacked(r, 90, 7, 2, true, s.cycleDebit());
        }
        CobolRecords.putText(r, 97, 10, s.groupId(), cs);
        return r;
    }

    /** ARRYFILE's ARR-ARRAY-REC: the id, five (balance, COMP-3 debit) slots, four blank bytes. */
    byte[] balances(Balances b) {
        byte[] r = CobolRecords.blank(BALANCES_LENGTH, cs);
        CobolRecords.putZoned(r, 0, 11, 0, false, BigDecimal.valueOf(b.id()), cs);
        int at = 11;
        for (BalanceSlot slot : b.slots()) {
            CobolRecords.putZoned(r, at, 12, 2, true, slot.balance(), cs);
            CobolRecords.putPacked(r, at + 12, 7, 2, true, slot.cycleDebit());
            at += 19;
        }
        return r;
    }

    /** VBRCFILE's 12-byte VBRC-REC1. */
    byte[] statusRow(StatusRow s) {
        byte[] r = CobolRecords.blank(STATUS_ROW_LENGTH, cs);
        CobolRecords.putZoned(r, 0, 11, 0, false, BigDecimal.valueOf(s.id()), cs);
        CobolRecords.putText(r, 11, 1, s.activeStatus(), cs);
        return r;
    }

    /** VBRCFILE's 39-byte VBRC-REC2. */
    byte[] balanceRow(BalanceRow b) {
        byte[] r = CobolRecords.blank(BALANCE_ROW_LENGTH, cs);
        CobolRecords.putZoned(r, 0, 11, 0, false, BigDecimal.valueOf(b.id()), cs);
        CobolRecords.putZoned(r, 11, 12, 2, true, b.balance(), cs);
        CobolRecords.putZoned(r, 23, 12, 2, true, b.creditLimit(), cs);
        CobolRecords.putText(r, 35, 4, b.reissueYear(), cs);
        return r;
    }

    private String text(byte[] r, int offset, int length) {
        return CobolRecords.text(r, offset, length, cs);
    }

    private BigDecimal number(byte[] r, int offset, int length, int scale, String name) {
        BigDecimal v = CobolRecords.zoned(r, offset, length, scale, cs);
        if (v == null) {
            throw new IllegalStateException("data exception: " + name + " holds no number");
        }
        return v;
    }
}
