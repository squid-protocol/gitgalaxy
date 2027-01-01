package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.accountdeletion.AccountDeletion;
import com.gitgalaxy.modernized.accountdeletion.AccountDeletion.Result;
import com.gitgalaxy.modernized.bank.AccountRows;
import com.gitgalaxy.modernized.bank.BankTask;
import com.gitgalaxy.modernized.bank.Commareas;
import com.gitgalaxy.modernized.bank.Entry;
import com.gitgalaxy.modernized.bank.Incident;
import com.gitgalaxy.modernized.bank.SqlAnswer;
import com.gitgalaxy.modernized.bank.Sqlca;
import com.gitgalaxy.modernized.bank.Text;
import com.gitgalaxy.modernized.bank.TransactionRows;
import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.sql.DetSql;
import com.gitgalaxy.modernized.dto.contract.DelaccDfhcommarea;
import com.gitgalaxy.modernized.dto.db2.AccountRow;
import com.gitgalaxy.modernized.dto.db2.ProctranRow;
import com.gitgalaxy.modernized.repository.db2.AccountRepository;
import com.gitgalaxy.modernized.repository.db2.ProctranRepository;

import java.time.LocalDate;

import org.springframework.stereotype.Service;

/** DELACC: the service behind the delete-account screen. */
@Service
public class DelaccService {

    private static final String DELETED_AT_BRANCH = "ODA";

    private final AccountRepository accounts;
    private final ProctranRepository transactions;
    private final Entry entry = new Entry("DELACC", this::runTask);

    public DelaccService(AccountRepository accounts, ProctranRepository transactions) {
        this.accounts = accounts;
        this.transactions = transactions;
    }

    public void runTask(CicsTask task) {
        BankTask.serve(task, "DELACC", Commareas.DELETE_ACCOUNT, this::delete);
    }

    private void delete(BankTask task, DelaccDfhcommarea request) {
        Result result = new AccountDeletion(new Tables(task, request))
                .delete(Text.digits(request.getParmsSubpgmAccno(), 8));
        if (result != Result.DELETED) {
            request.setParmsSubpgmDelSuccess("N");
            request.setParmsSubpgmDelFailCd(result == Result.NOT_FOUND ? "1" : "3");
        }
    }

    /** The tables for one deletion; the reply shows the account from the moment it is read. */
    private final class Tables implements AccountDeletion.Ledger {

        private final BankTask task;
        private final DelaccDfhcommarea reply;
        private final Sqlca sqlca = new Sqlca();

        Tables(BankTask task, DelaccDfhcommarea reply) {
            this.task = task;
            this.reply = reply;
        }

        @Override
        public SqlAnswer<AccountRow> find(String number) {
            SqlAnswer<AccountRow> found = sqlca.answer(DetSql.selectOne(sqlca.area, "DELACC:248",
                    () -> accounts.selectL248Delacc(AccountRows.key(number)), BankTask.CHARSET), AccountRows::row);
            if (found.isNormal()) {
                show(reply, found.row());
            }
            return found;
        }

        @Override
        public int delete(String number) {
            DetSql.update(sqlca.area, "DELACC:438", () -> accounts.deleteL438Delacc(AccountRows.key(number)), true,
                    BankTask.CHARSET);
            return sqlca.code();
        }

        @Override
        public void record(AccountRow deleted) {
            ProctranRow row = transaction(deleted);
            DetSql.update(sqlca.area, "DELACC:521",
                    () -> transactions.insertL521Delacc(TransactionRows.columns(row)), false, BankTask.CHARSET);
            if (sqlca.code() != 0) {
                cannotRecord(row, sqlca.code());
            }
        }

        private ProctranRow transaction(AccountRow deleted) {
            long now = task.clock();
            ProctranRow row = new ProctranRow();
            row.setProctranEyecatcher("PRTR");
            row.setProctranSortcode(deleted.getAccountSortcode());
            row.setProctranNumber(deleted.getAccountNumber());
            row.setProctranDate(CicsTask.formatDate(now, "DDMMYYYY", "."));
            row.setProctranTime(CicsTask.formatTime(now, ""));
            row.setProctranRef(Text.digits(task.taskNumber(), 12));
            row.setProctranType(DELETED_AT_BRANCH);
            row.setProctranDesc(customerNumber(deleted) + Text.fit(deleted.getAccountType(), 8)
                    + Text.digits(digits(deleted.getAccountLastStatement()), 8)
                    + Text.digits(digits(deleted.getAccountNextStatement()), 8) + "DELETE");
            row.setProctranAmount(deleted.getAccountActualBalance());
            return row;
        }

        /** The account is gone but its transaction is not stored: the abend undoes the deletion. */
        private void cannotRecord(ProctranRow row, int sqlCode) {
            String text = TransactionRows.logged(row);
            task.report(new Incident("HWPT", 0, 0, sqlCode, "WPD010 - Unable to  WRITE to PROCTRAN row "
                    + "datastore with the following data:" + text + " EIBRESP=" + Incident.code(0) + " RESP2="
                    + Incident.code(0)));
            task.log("In DELACC (WPD010) UNABLE TO WRITE TO PROCTRAN ROW DATASTORE SQLCODE="
                    + Incident.code(sqlCode) + "WITH THE FOLLOWING DATA:" + text);
            task.abend("HWPT");
        }

        @Override
        public void cannotRead(String number, int sqlCode) {
            task.log("Issue with ACCOUNT row select. SQLCODE=" + Incident.code(sqlCode) + " . For Account " + number
                    + " and Sortcode" + BankTask.SORT_CODE);
            task.abend("HRAC");
        }
    }

    /** The reply's picture of the account, as it was before it was deleted. */
    private static void show(DelaccDfhcommarea reply, AccountRow account) {
        reply.setParmsSubpgmEye(account.getAccountEyecatcher());
        reply.setParmsSubpgmCustno(customerNumber(account));
        reply.setParmsSubpgmScode(account.getAccountSortcode());
        reply.setParmsSubpgmAccno(Integer.valueOf(account.getAccountNumber()));
        reply.setParmsSubpgmAccType(account.getAccountType());
        reply.setParmsSubpgmIntRate(account.getAccountInterestRate().abs());
        reply.setParmsSubpgmOpened(digits(account.getAccountOpened()));
        reply.setParmsSubpgmOverdraft(Math.abs(account.getAccountOverdraftLimit()) % 100_000_000);
        reply.setParmsSubpgmLastStmtDt(digits(account.getAccountLastStatement()));
        reply.setParmsSubpgmNextStmtDt(digits(account.getAccountNextStatement()));
        reply.setParmsSubpgmAvailBal(account.getAccountAvailableBalance());
        reply.setParmsSubpgmActualBal(account.getAccountActualBalance());
        reply.setParmsSubpgmSuccess(" ");
        reply.setParmsSubpgmDelSuccess("Y");
        reply.setParmsSubpgmDelFailCd(" ");
    }

    /** The column is text, the record's field is a number: text that is no number becomes zeros. */
    private static String customerNumber(AccountRow account) {
        return Text.digits(Text.enteredNumber(account.getAccountCustomerNumber()), 10);
    }

    /** A date as the eight digits ddmmyyyy. */
    private static int digits(LocalDate date) {
        return date.getDayOfMonth() * 1_000_000 + date.getMonthValue() * 10_000 + date.getYear();
    }

    public DelaccDfhcommarea handleLink(DelaccDfhcommarea request) {
        return entry.link(request);
    }

    public DelaccDfhcommarea handleLink(DelaccDfhcommarea request, byte[] area) {
        return entry.link(request, area);
    }

    /** The bytes the last {@code handleLink} with bytes left in the COMMAREA (null: none). */
    public byte[] lastLinkBytes() {
        return entry.lastLinkBytes();
    }
}
