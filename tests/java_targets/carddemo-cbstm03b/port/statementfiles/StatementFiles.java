package com.gitgalaxy.modernized.statementfiles;

import com.gitgalaxy.modernized.batchjob.BatchFile;
import com.gitgalaxy.modernized.batchjob.BatchStep;
import com.gitgalaxy.modernized.batchjob.Masters;

/** The four files a statement is made from. The first two are read in key order, the other two by key. */
public final class StatementFiles {

    public static final String TRANSACTIONS = "TRNXFILE";
    public static final String CROSS_REFERENCES = "XREFFILE";
    public static final String CUSTOMERS = "CUSTFILE";
    public static final String ACCOUNTS = "ACCTFILE";

    public final BatchFile transactions;
    public final BatchFile crossReferences;
    public final BatchFile customers;
    public final BatchFile accounts;

    public StatementFiles(BatchStep step, Masters masters) {
        transactions = step.keyedInOrder(TRANSACTIONS, masters.transactionsByCard);
        crossReferences = step.keyedInOrder(CROSS_REFERENCES, masters.crossReferences);
        customers = step.keyed(CUSTOMERS, masters.customers);
        accounts = step.keyed(ACCOUNTS, masters.accounts);
    }
}
