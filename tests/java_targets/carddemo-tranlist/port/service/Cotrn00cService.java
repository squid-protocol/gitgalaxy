package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.Cotrn00cCarddemoCommarea;
import com.gitgalaxy.modernized.dto.screen.Cotrn0aScreen;
import com.gitgalaxy.modernized.online.CardDemoFiles;
import com.gitgalaxy.modernized.online.ConversationScreen;
import com.gitgalaxy.modernized.online.Decimal;
import com.gitgalaxy.modernized.online.Entry;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.ListPosition;
import com.gitgalaxy.modernized.online.OnlineTask;
import com.gitgalaxy.modernized.online.Pager;
import com.gitgalaxy.modernized.online.ScreenMap;
import com.gitgalaxy.modernized.online.SessionLayout;
import com.gitgalaxy.modernized.online.Text;
import com.gitgalaxy.modernized.online.Transaction;
import com.gitgalaxy.modernized.transactionlist.TransactionList;

import java.util.List;
import java.util.stream.IntStream;

import org.springframework.stereotype.Service;

/** COTRN00C (transaction CT00): the CICS side of the transaction list. The rules are in {@link TransactionList}. */
@Service
public class Cotrn00cService {

    private static final SessionLayout<Cotrn00cCarddemoCommarea> SESSION = SessionLayout.of(
            Cotrn00cCarddemoCommarea.class, Cotrn00cCarddemoCommarea::new, ListPosition.layout("cdemoCt00"));
    private static final ScreenMap MAP = new ScreenMap(Cotrn0aScreen.MAP, Cotrn0aScreen.MAPSET, Cotrn0aScreen.LAYOUT,
            Cotrn0aScreen.class, Cotrn0aScreen::fromValues);

    private final CardDemoFiles files;
    private final Entry entry = new Entry(TransactionList.PROGRAM, this::runTask);

    public Cotrn00cService(CardDemoFiles files) {
        this.files = files;
    }

    public void runTask(CicsTask task) {
        OnlineTask.run(task, SESSION, online -> {
            ListScreen screen = new ListScreen(online);
            screen.run(new TransactionList(screen), ListPosition.newSession());
        });
    }

    private final class ListScreen extends ConversationScreen implements TransactionList.Terminal {

        ListScreen(OnlineTask online) {
            super(online, MAP, TransactionList.TRANSACTION, TransactionList.PROGRAM);
        }

        @Override
        public String typedSearch() {
            return screen.get("TRNIDIN", Transaction.ID_WIDTH);
        }

        @Override
        public void clearSearch() {
            screen.set("TRNIDIN", "");
        }

        @Override
        public List<TransactionList.Row> rows() {
            return IntStream.rangeClosed(1, Pager.ROWS)
                    .mapToObj(row -> new TransactionList.Row(screen.get("SEL" + Text.digits(row, 4), 1),
                            screen.get("TRNID" + Text.digits(row, 2), Transaction.ID_WIDTH)))
                    .toList();
        }

        @Override
        public void clearRows() {
            for (int row = 1; row <= Pager.ROWS; row++) {
                fillInRow(row, "", "", "", "");
            }
        }

        @Override
        public void fillInRow(int row, String record) {
            Transaction transaction = Transaction.parse(record);
            String day = transaction.originated();
            String date = day.substring(5, 7) + "/" + day.substring(8, 10) + "/" + day.substring(2, 4);
            fillInRow(row, transaction.id(), date, transaction.description(), Decimal.signed(transaction.amount(), 8));
        }

        private void fillInRow(int row, String id, String date, String description, String amount) {
            screen.set("TRNID" + Text.digits(row, 2), id);
            screen.set("TDATE" + Text.digits(row, 2), date);
            screen.set("TDESC" + Text.digits(row, 2), description);
            screen.set("TAMT" + Text.digits(row, 3), amount);
        }

        @Override
        public void fillInPageNumber(String page) {
            screen.set("PAGENUM", page);
        }

        @Override
        public void show(String message) {
            show(message, "TRNIDIN");
        }

        @Override
        public void showOver(String message) {
            send(message, "TRNIDIN", "CURSOR");
        }

        @Override
        public FileAnswer startBrowse(String id) {
            return online.startBrowse(files.transactions, id);
        }

        @Override
        public FileAnswer readNext(String id) {
            return online.readNext(files.transactions, id);
        }

        @Override
        public FileAnswer readPrevious(String id) {
            return online.readPrevious(files.transactions, id);
        }

        @Override
        public void endBrowse() {
            online.endBrowse(files.transactions);
        }
    }

    // ---- entry points for callers that hold the COMMAREA as an object ----

    public Object handleTransaction(String transid, Cotrn00cCarddemoCommarea request) {
        return entry.transaction(transid, request);
    }

    public Object handleTransaction(String transid, Cotrn00cCarddemoCommarea request, byte[] area) {
        return entry.transaction(transid, request, area);
    }

    public Cotrn00cCarddemoCommarea handleLink(Cotrn00cCarddemoCommarea request) {
        return entry.link(request);
    }

    public Cotrn00cCarddemoCommarea handleLink(Cotrn00cCarddemoCommarea request, byte[] area) {
        return entry.link(request, area);
    }

    public byte[] lastAnswerBytes() {
        return entry.lastAnswerBytes();
    }

    public byte[] lastLinkBytes() {
        return entry.lastLinkBytes();
    }
}
