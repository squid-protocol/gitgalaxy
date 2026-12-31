package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.Cotrn01cCarddemoCommarea;
import com.gitgalaxy.modernized.dto.screen.Cotrn1aScreen;
import com.gitgalaxy.modernized.online.CardDemoFiles;
import com.gitgalaxy.modernized.online.ConversationScreen;
import com.gitgalaxy.modernized.online.Decimal;
import com.gitgalaxy.modernized.online.Entry;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.ListPosition;
import com.gitgalaxy.modernized.online.OnlineTask;
import com.gitgalaxy.modernized.online.ScreenMap;
import com.gitgalaxy.modernized.online.SessionLayout;
import com.gitgalaxy.modernized.online.Transaction;
import com.gitgalaxy.modernized.transactionview.TransactionView;

import java.util.List;

import org.springframework.stereotype.Service;

/** COTRN01C (transaction CT01): the CICS side of the transaction view. The rules are in {@link TransactionView}. */
@Service
public class Cotrn01cService {

    private static final SessionLayout<Cotrn01cCarddemoCommarea> SESSION = SessionLayout.of(
            Cotrn01cCarddemoCommarea.class, Cotrn01cCarddemoCommarea::new, ListPosition.layout("cdemoCt01"));
    private static final ScreenMap MAP = new ScreenMap(Cotrn1aScreen.MAP, Cotrn1aScreen.MAPSET, Cotrn1aScreen.LAYOUT,
            Cotrn1aScreen.class, Cotrn1aScreen::fromValues);
    private static final List<String> DETAILS = List.of("TRNID", "CARDNUM", "TTYPCD", "TCATCD", "TRNSRC", "TRNAMT",
            "TDESC", "TORIGDT", "TPROCDT", "MID", "MNAME", "MCITY", "MZIP");

    private final CardDemoFiles files;
    private final Entry entry = new Entry(TransactionView.PROGRAM, this::runTask);

    public Cotrn01cService(CardDemoFiles files) {
        this.files = files;
    }

    public void runTask(CicsTask task) {
        OnlineTask.run(task, SESSION, online -> {
            ViewScreen screen = new ViewScreen(online);
            screen.run(new TransactionView(screen), ListPosition.newSession());
        });
    }

    private final class ViewScreen extends ConversationScreen implements TransactionView.Terminal {

        ViewScreen(OnlineTask online) {
            super(online, MAP, TransactionView.TRANSACTION, TransactionView.PROGRAM);
        }

        @Override
        public String typedId() {
            return screen.get("TRNIDIN", Transaction.ID_WIDTH);
        }

        @Override
        public void fillInId(String id) {
            screen.set("TRNIDIN", id);
        }

        @Override
        public void clearId() {
            screen.set("TRNIDIN", "");
        }

        @Override
        public void clearDetails() {
            DETAILS.forEach(field -> screen.set(field, ""));
        }

        @Override
        public void fillInDetails(Transaction transaction) {
            screen.set("TRNID", transaction.id());
            screen.set("CARDNUM", transaction.cardNumber());
            screen.set("TTYPCD", transaction.type());
            screen.set("TCATCD", transaction.category());
            screen.set("TRNSRC", transaction.source());
            screen.set("TRNAMT", Decimal.signed(transaction.amount(), 8));
            screen.set("TDESC", transaction.description());
            screen.set("TORIGDT", transaction.originated());
            screen.set("TPROCDT", transaction.processed());
            screen.set("MID", transaction.merchantId());
            screen.set("MNAME", transaction.merchantName());
            screen.set("MCITY", transaction.merchantCity());
            screen.set("MZIP", transaction.merchantZip());
        }

        @Override
        public FileAnswer readTransaction(String id) {
            return online.readForUpdate(files.transactions, id);
        }
    }

    // ---- entry points for callers that hold the COMMAREA as an object ----

    public Object handleTransaction(String transid, Cotrn01cCarddemoCommarea request) {
        return entry.transaction(transid, request);
    }

    public Object handleTransaction(String transid, Cotrn01cCarddemoCommarea request, byte[] area) {
        return entry.transaction(transid, request, area);
    }

    public Cotrn01cCarddemoCommarea handleLink(Cotrn01cCarddemoCommarea request) {
        return entry.link(request);
    }

    public Cotrn01cCarddemoCommarea handleLink(Cotrn01cCarddemoCommarea request, byte[] area) {
        return entry.link(request, area);
    }

    public byte[] lastAnswerBytes() {
        return entry.lastAnswerBytes();
    }

    public byte[] lastLinkBytes() {
        return entry.lastLinkBytes();
    }
}
