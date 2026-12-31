package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.call.CobolRef;
import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.Cotrn02cCarddemoCommarea;
import com.gitgalaxy.modernized.dto.screen.Cotrn2aScreen;
import com.gitgalaxy.modernized.online.CardDemoFiles;
import com.gitgalaxy.modernized.online.ConversationScreen;
import com.gitgalaxy.modernized.online.Decimal;
import com.gitgalaxy.modernized.online.Entry;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.LastTransaction;
import com.gitgalaxy.modernized.online.ListPosition;
import com.gitgalaxy.modernized.online.OnlineTask;
import com.gitgalaxy.modernized.online.ScreenMap;
import com.gitgalaxy.modernized.online.SessionLayout;
import com.gitgalaxy.modernized.online.Transaction;
import com.gitgalaxy.modernized.transactionentry.TransactionEntry;
import com.gitgalaxy.modernized.transactionentry.TransactionForm;

import java.math.BigDecimal;
import java.util.List;
import java.util.function.Consumer;

import org.springframework.beans.factory.ObjectProvider;
import org.springframework.stereotype.Service;

/** COTRN02C (transaction CT02): the CICS side of adding a transaction. The rules are in {@link TransactionEntry}. */
@Service
public class Cotrn02cService {

    private static final SessionLayout<Cotrn02cCarddemoCommarea> SESSION = SessionLayout.of(
            Cotrn02cCarddemoCommarea.class, Cotrn02cCarddemoCommarea::new, ListPosition.layout("cdemoCt02"));
    private static final ScreenMap MAP = new ScreenMap(Cotrn2aScreen.MAP, Cotrn2aScreen.MAPSET, Cotrn2aScreen.LAYOUT,
            Cotrn2aScreen.class, Cotrn2aScreen::fromValues);
    private static final List<String> FIELDS = List.of("ACTIDIN", "CARDNIN", "TTYPCD", "TCATCD", "TRNSRC", "TRNAMT",
            "TDESC", "TORIGDT", "TPROCDT", "MID", "MNAME", "MCITY", "MZIP", "CONFIRM");

    private final CardDemoFiles files;
    private final ObjectProvider<CsutldtcService> dateCheck;
    private final Entry entry = new Entry(TransactionEntry.PROGRAM, this::runTask);

    public Cotrn02cService(CardDemoFiles files, ObjectProvider<CsutldtcService> dateCheck) {
        this.files = files;
        this.dateCheck = dateCheck;
    }

    public void runTask(CicsTask task) {
        OnlineTask.run(task, SESSION, online -> {
            EntryScreen screen = new EntryScreen(online);
            screen.run(new TransactionEntry(screen), ListPosition.newSession());
        });
    }

    private final class EntryScreen extends ConversationScreen implements TransactionEntry.Terminal {

        EntryScreen(OnlineTask online) {
            super(online, MAP, TransactionEntry.TRANSACTION, TransactionEntry.PROGRAM);
        }

        @Override
        public String typedAccountId() {
            return screen.get("ACTIDIN", 11);
        }

        @Override
        public String typedCardNumber() {
            return screen.get("CARDNIN", 16);
        }

        @Override
        public TransactionForm typedTransaction() {
            return new TransactionForm(screen.get("TTYPCD", 2), screen.get("TCATCD", 4), screen.get("TRNSRC", 10),
                    screen.get("TDESC", 60), screen.get("TRNAMT", 12), screen.get("TORIGDT", 10),
                    screen.get("TPROCDT", 10), screen.get("MID", 9), screen.get("MNAME", 30), screen.get("MCITY", 25),
                    screen.get("MZIP", 10));
        }

        @Override
        public String typedConfirmation() {
            return screen.get("CONFIRM", 1);
        }

        @Override
        public void fillInAccountId(String accountId) {
            screen.set("ACTIDIN", accountId);
        }

        @Override
        public void fillInCardNumber(String cardNumber) {
            screen.set("CARDNIN", cardNumber);
        }

        @Override
        public void fillInAmount(BigDecimal amount) {
            screen.set("TRNAMT", Decimal.signed(amount, 8));
        }

        @Override
        public void fillInTransaction(Transaction transaction) {
            screen.set("TTYPCD", transaction.type());
            screen.set("TCATCD", transaction.category());
            screen.set("TRNSRC", transaction.source());
            screen.set("TDESC", transaction.description());
            screen.set("TORIGDT", transaction.originated());
            screen.set("TPROCDT", transaction.processed());
            screen.set("MID", transaction.merchantId());
            screen.set("MNAME", transaction.merchantName());
            screen.set("MCITY", transaction.merchantCity());
            screen.set("MZIP", transaction.merchantZip());
            fillInAmount(transaction.amount());
        }

        @Override
        public void clearFields() {
            FIELDS.forEach(field -> screen.set(field, ""));
        }

        @Override
        public FileAnswer readCardOf(String accountId) {
            return online.read(files.crossReferencesByAccount, accountId);
        }

        @Override
        public FileAnswer readAccountOf(String cardNumber) {
            return online.read(files.crossReferences, cardNumber);
        }

        @Override
        public Transaction lastTransaction(Consumer<String> report) {
            return LastTransaction.read(online, files.transactions, report);
        }

        @Override
        public FileAnswer addTransaction(Transaction transaction) {
            return online.write(files.transactions, transaction.id(), transaction.format());
        }

        /** CSUTLDTC answers severity 0000 for a date; message 2513, a date before October 1582, is accepted too. */
        @Override
        public boolean isDate(String date) {
            CobolRef<String> result = CobolRef.of(" ".repeat(80));
            dateCheck.getObject().handleCall(CobolRef.of(date), CobolRef.of("YYYY-MM-DD"), result);
            String severity = result.get().substring(0, 4);
            String message = result.get().substring(15, 19);
            return severity.equals("0000") || message.equals("2513");
        }
    }

    // ---- entry points for callers that hold the COMMAREA as an object ----

    public Object handleTransaction(String transid, Cotrn02cCarddemoCommarea request) {
        return entry.transaction(transid, request);
    }

    public Object handleTransaction(String transid, Cotrn02cCarddemoCommarea request, byte[] area) {
        return entry.transaction(transid, request, area);
    }

    public Cotrn02cCarddemoCommarea handleLink(Cotrn02cCarddemoCommarea request) {
        return entry.link(request);
    }

    public Cotrn02cCarddemoCommarea handleLink(Cotrn02cCarddemoCommarea request, byte[] area) {
        return entry.link(request, area);
    }

    public byte[] lastAnswerBytes() {
        return entry.lastAnswerBytes();
    }

    public byte[] lastLinkBytes() {
        return entry.lastLinkBytes();
    }
}
