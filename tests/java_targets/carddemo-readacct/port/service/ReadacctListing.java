package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.account.Account;
import com.gitgalaxy.modernized.batch.Sysout;
import java.math.BigDecimal;
import java.nio.charset.Charset;

/** The job's SYSOUT: what CBACT01C DISPLAYs, numbers as DISPLAY shows them (zoned digits, sign overpunched). */
final class ReadacctListing {

    private final Charset cs;

    ReadacctListing(Charset cs) {
        this.cs = cs;
    }

    void line(String text) {
        Sysout.display(text);
    }

    /** One account's detail block. */
    void account(Account a) {
        Sysout.display("ACCT-ID                 :", Sysout.number(BigDecimal.valueOf(a.id()), 11, 0, false));
        Sysout.display("ACCT-ACTIVE-STATUS      :", a.activeStatus());
        Sysout.display("ACCT-CURR-BAL           :", amount(a.currentBalance()));
        Sysout.display("ACCT-CREDIT-LIMIT       :", amount(a.creditLimit()));
        Sysout.display("ACCT-CASH-CREDIT-LIMIT  :", amount(a.cashCreditLimit()));
        Sysout.display("ACCT-OPEN-DATE          :", a.openDate());
        Sysout.display("ACCT-EXPIRAION-DATE     :", a.expirationDate());
        Sysout.display("ACCT-REISSUE-DATE       :", a.reissueDate());
        Sysout.display("ACCT-CURR-CYC-CREDIT    :", amount(a.cycleCredit()));
        Sysout.display("ACCT-CURR-CYC-DEBIT     :", amount(a.cycleDebit()));
        Sysout.display("ACCT-GROUP-ID           :", a.groupId());
        Sysout.display("-------------------------------------------------");
    }

    /** The two variable-length rows, as written. */
    void rows(byte[] statusRow, byte[] balanceRow) {
        Sysout.display("VBRC-REC1:", text(statusRow));
        Sysout.display("VBRC-REC2:", text(balanceRow));
    }

    /** The account master record as read, whole. */
    void record(byte[] record) {
        Sysout.display(text(record));
    }

    /**
     * A FILE STATUS as four digits: "35" is 0035; a status that is not two digits, or an implementor status
     * (9x), is its first character and the second's byte value in three digits ("9A" is 9065 in Latin-1).
     */
    void fileStatus(String status) {
        boolean digits = status.chars().allMatch(c -> c >= '0' && c <= '9');
        String four = !digits || status.charAt(0) == '9'
                ? status.charAt(0) + String.format("%03d", status.substring(1, 2).getBytes(cs)[0] & 0xff)
                : "00" + status;
        Sysout.display("FILE STATUS IS: NNNN", four);
    }

    private static String amount(BigDecimal v) {
        return Sysout.number(v, 12, 2, true);
    }

    private String text(byte[] record) {
        return new String(record, cs);
    }
}
