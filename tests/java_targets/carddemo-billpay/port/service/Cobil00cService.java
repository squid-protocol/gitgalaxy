package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.billpayment.BillPayment;
import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.Cobil00cCarddemoCommarea;
import com.gitgalaxy.modernized.dto.screen.Cobil0aScreen;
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

import java.math.BigDecimal;
import java.time.LocalDateTime;
import java.util.function.Consumer;

import org.springframework.stereotype.Service;

/** COBIL00C (transaction CB00): the CICS side of the bill payment. The rules are in {@link BillPayment}. */
@Service
public class Cobil00cService {

    private static final SessionLayout<Cobil00cCarddemoCommarea> SESSION = SessionLayout.of(
            Cobil00cCarddemoCommarea.class, Cobil00cCarddemoCommarea::new, ListPosition.layout("cdemoCb00"));
    private static final ScreenMap MAP = new ScreenMap(Cobil0aScreen.MAP, Cobil0aScreen.MAPSET, Cobil0aScreen.LAYOUT,
            Cobil0aScreen.class, Cobil0aScreen::fromValues);

    private final CardDemoFiles files;
    private final Entry entry = new Entry(BillPayment.PROGRAM, this::runTask);

    public Cobil00cService(CardDemoFiles files) {
        this.files = files;
    }

    public void runTask(CicsTask task) {
        OnlineTask.run(task, SESSION, online -> {
            PaymentScreen screen = new PaymentScreen(online);
            screen.run(new BillPayment(screen), ListPosition.newSession());
        });
    }

    private final class PaymentScreen extends ConversationScreen implements BillPayment.Terminal {

        PaymentScreen(OnlineTask online) {
            super(online, MAP, BillPayment.TRANSACTION, BillPayment.PROGRAM);
        }

        @Override
        public String typedAccountId() {
            return screen.get("ACTIDIN", 11);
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
        public void fillInBalance(BigDecimal balance) {
            screen.set("CURBAL", Decimal.signed(balance, 10));
        }

        @Override
        public void clearFields() {
            screen.set("ACTIDIN", "");
            screen.set("CURBAL", "");
            screen.set("CONFIRM", "");
        }

        @Override
        public FileAnswer openAccount(String accountId) {
            return online.readForUpdate(files.accounts, accountId);
        }

        @Override
        public FileAnswer saveAccount(String record) {
            return online.rewrite(files.accounts, record);
        }

        @Override
        public FileAnswer readCardOf(String accountId) {
            return online.read(files.crossReferencesByAccount, accountId);
        }

        @Override
        public Transaction lastTransaction(Consumer<String> report) {
            return LastTransaction.read(online, files.transactions, report);
        }

        @Override
        public FileAnswer addTransaction(Transaction transaction) {
            return online.write(files.transactions, transaction.id(), transaction.format());
        }

        @Override
        public LocalDateTime now() {
            return online.now();
        }
    }

    // ---- entry points for callers that hold the COMMAREA as an object ----

    public Object handleTransaction(String transid, Cobil00cCarddemoCommarea request) {
        return entry.transaction(transid, request);
    }

    public Object handleTransaction(String transid, Cobil00cCarddemoCommarea request, byte[] area) {
        return entry.transaction(transid, request, area);
    }

    public Cobil00cCarddemoCommarea handleLink(Cobil00cCarddemoCommarea request) {
        return entry.link(request);
    }

    public Cobil00cCarddemoCommarea handleLink(Cobil00cCarddemoCommarea request, byte[] area) {
        return entry.link(request, area);
    }

    public byte[] lastAnswerBytes() {
        return entry.lastAnswerBytes();
    }

    public byte[] lastLinkBytes() {
        return entry.lastLinkBytes();
    }
}
