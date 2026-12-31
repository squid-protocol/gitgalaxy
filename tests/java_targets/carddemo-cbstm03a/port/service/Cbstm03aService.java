package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.batch.CobolAbend;
import com.gitgalaxy.modernized.batch.CobolFiles;
import com.gitgalaxy.modernized.batch.DatasetResolver;
import com.gitgalaxy.modernized.batch.Dd;
import com.gitgalaxy.modernized.batchjob.Account;
import com.gitgalaxy.modernized.batchjob.BatchFile;
import com.gitgalaxy.modernized.batchjob.BatchStep;
import com.gitgalaxy.modernized.batchjob.CrossReference;
import com.gitgalaxy.modernized.batchjob.Masters;
import com.gitgalaxy.modernized.statement.CardTransaction;
import com.gitgalaxy.modernized.statement.CardTransactions;
import com.gitgalaxy.modernized.statement.Customer;
import com.gitgalaxy.modernized.statement.HtmlLayout;
import com.gitgalaxy.modernized.statement.Statement;
import com.gitgalaxy.modernized.statement.TextLayout;
import com.gitgalaxy.modernized.statementfiles.StatementFiles;

import java.util.List;

import org.springframework.stereotype.Service;

/** CBSTM03A: writes a statement for every card, as text and as a web page. */
@Service
public class Cbstm03aService {

    private final Masters masters;
    private final DatasetResolver datasets;
    private final CobolFiles files;

    public Cbstm03aService(Masters masters, DatasetResolver datasets, CobolFiles files) {
        this.masters = masters;
        this.datasets = datasets;
        this.files = files;
    }

    /** The step's RETURN-CODE, or a CobolAbend. {@code parm} is not used. */
    public int runBatch(List<Dd> dds, String parm) {
        BatchStep step = new BatchStep("CBSTM03A", files, datasets, dds);
        RunningStep.current().listing().forEach(step::print);
        new Run(step, new StatementFiles(step, masters)).writeStatements();
        return 0;
    }

    public int runProgram() {
        return runBatch(List.of(), "");
    }

    private static final class Run {

        private static final String WARNING = "04";

        private final BatchStep step;
        private final StatementFiles in;
        private final BatchFile text;
        private final BatchFile html;

        Run(BatchStep step, StatementFiles in) {
            this.step = step;
            this.in = in;
            text = step.sequential("STMTFILE", TextLayout.WIDTH);
            html = step.sequential("HTMLFILE", HtmlLayout.WIDTH);
        }

        void writeStatements() {
            text.openOutput();
            html.openOutput();
            CardTransactions transactions = readTransactions();
            open(in.crossReferences, StatementFiles.CROSS_REFERENCES);
            open(in.customers, StatementFiles.CUSTOMERS);
            open(in.accounts, StatementFiles.ACCOUNTS);

            for (CrossReference card = nextCard(); card != null; card = nextCard()) {
                Statement statement = statement(card, transactions);
                TextLayout.lines(statement).forEach(line -> write(text, line));
                HtmlLayout.lines(statement).forEach(line -> write(html, line));
            }

            close(in.transactions, StatementFiles.TRANSACTIONS);
            close(in.crossReferences, StatementFiles.CROSS_REFERENCES);
            close(in.customers, StatementFiles.CUSTOMERS);
            close(in.accounts, StatementFiles.ACCOUNTS);
            text.close();
            html.close();
        }

        private CardTransactions readTransactions() {
            CardTransactions transactions = new CardTransactions();
            open(in.transactions, StatementFiles.TRANSACTIONS);
            String record = in.transactions.next();
            // a file without any transaction is an error; the end of the file is expected only after the first
            require(in.transactions, "READING " + StatementFiles.TRANSACTIONS, BatchFile.OK, WARNING);
            while (record != null) {
                transactions.add(CardTransaction.parse(record));
                record = nextOrEnd(in.transactions, StatementFiles.TRANSACTIONS);
            }
            return transactions;
        }

        /** Null after the last card. */
        private CrossReference nextCard() {
            String record = nextOrEnd(in.crossReferences, StatementFiles.CROSS_REFERENCES);
            return record == null ? null : CrossReference.parse(record);
        }

        private Statement statement(CrossReference card, CardTransactions transactions) {
            String customer = find(in.customers, StatementFiles.CUSTOMERS, card.customerId());
            Account account = new Account(find(in.accounts, StatementFiles.ACCOUNTS, card.accountId()));
            return new Statement(Customer.parse(customer), account.id(), account.balance(),
                    transactions.of(card.cardNumber()));
        }

        private void open(BatchFile file, String name) {
            require(file.openInput(), "OPENING " + name, BatchFile.OK, WARNING);
        }

        private void close(BatchFile file, String name) {
            require(file.close(), "CLOSING " + name, BatchFile.OK, WARNING);
        }

        private String nextOrEnd(BatchFile file, String name) {
            String record = file.next();
            require(file, "READING " + name, BatchFile.OK, BatchFile.END);
            return record;
        }

        private String find(BatchFile file, String name, String key) {
            String record = file.find(key);
            require(file, "READING " + name, BatchFile.OK);
            return record;
        }

        /** Stops the step unless the file's last operation ended with one of the {@code accepted} statuses. */
        private void require(BatchFile file, String doing, String... accepted) {
            if (!List.of(accepted).contains(file.status())) {
                step.print("ERROR " + doing);
                step.print("RETURN CODE: " + file.status());
                step.print("ABENDING PROGRAM");
                throw CobolAbend.user(0, "CEE3ABD");
            }
        }

        /** The program does not look at the status of its output files: the system stops it when a WRITE fails. */
        private static void write(BatchFile file, String line) {
            if (!file.write(line).status().startsWith("0")) {
                throw new IllegalStateException("a statement line could not be written: file status " + file.status());
            }
        }
    }
}
