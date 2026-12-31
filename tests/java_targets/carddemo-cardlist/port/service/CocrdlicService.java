package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cardlist.CardList;
import com.gitgalaxy.modernized.cardlist.Listing;
import com.gitgalaxy.modernized.cardlist.Row;
import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.CocrdlicCommarea;
import com.gitgalaxy.modernized.dto.screen.CcrdliaScreen;
import com.gitgalaxy.modernized.online.CardDemoFiles;
import com.gitgalaxy.modernized.online.Entry;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.OnlineTask;
import com.gitgalaxy.modernized.online.Screen;
import com.gitgalaxy.modernized.online.ScreenMap;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.SessionLayout;

import java.util.stream.Collectors;
import java.util.stream.IntStream;

import org.springframework.stereotype.Service;

/** COCRDLIC (transaction CCLI): the CICS side of the card list. The rules are in {@link CardList}. */
@Service
public class CocrdlicService {

    private static final String STATE = "wsThisProgcommarea.";
    private static final SessionLayout<CocrdlicCommarea> SESSION = SessionLayout.nested(CocrdlicCommarea.class,
            CocrdlicCommarea::new, "carddemoCommarea",
            STATE + "wsCaLastCardNum:16", STATE + "wsCaLastCardAcctId:#11",
            STATE + "wsCaFirstCardNum:16", STATE + "wsCaFirstCardAcctId:#11",
            STATE + "wsCaScreenNum:#1", STATE + "wsCaLastPageDisplayed:#1", STATE + "wsCaNextPageInd:1",
            STATE + "wsReturnFlag:1", STATE + "wsAllRows:196");
    private static final int RETURNED = 2000;
    private static final int ROWS = 7;
    private static final ScreenMap MAP = new ScreenMap(CcrdliaScreen.MAP, CcrdliaScreen.MAPSET, CcrdliaScreen.LAYOUT,
            CcrdliaScreen.class, CcrdliaScreen::fromValues);

    private final CardDemoFiles files;
    private final Entry entry = new Entry(CardList.PROGRAM, this::runTask);

    public CocrdlicService(CardDemoFiles files) {
        this.files = files;
    }

    public void runTask(CicsTask task) {
        OnlineTask.run(task, SESSION, online -> {
            boolean first = online.isFirst();
            Session session = first ? new Session() : online.session();
            Session kept = new CardList(new CardListTerminal(online), session).turn(online.foldedKey(), first);
            online.returnTo(CardList.TRANSACTION, kept, RETURNED);
        }, SessionLayout.PLAIN);
    }

    private final class CardListTerminal implements CardList.Terminal {
        private final OnlineTask online;
        private final Screen screen = new Screen();

        CardListTerminal(OnlineTask online) {
            this.online = online;
        }

        @Override
        public CardList.Typed receive() {
            MAP.receive(online, screen);
            return new CardList.Typed(screen.get("ACCTSID", 11), screen.get("CARDSID", 16),
                    IntStream.rangeClosed(1, ROWS).mapToObj(row -> screen.get("CRDSEL" + row, 1))
                            .collect(Collectors.joining()));
        }

        @Override
        public void show(Listing listing) {
            screen.clear();
            screen.header(CardList.TRANSACTION, CardList.PROGRAM, online.now());
            screen.set("PAGENO", listing.pageNumber());
            for (int row = 0; row < ROWS; row++) {
                showRow(listing, row);
            }
            showFilter("ACCTSID", listing.accountFilter(), listing.accountWrong());
            showFilter("CARDSID", listing.cardFilter(), listing.cardWrong());
            if (listing.isAccepted()) {
                screen.cursorAt("ACCTSID");
            }
            screen.set("INFOMSG", listing.prompt());
            screen.colour("INFOMSG", listing.prompt().isEmpty() ? Screen.DARK : Screen.NEUTRAL);
            screen.set("ERRMSG", listing.message());
            MAP.trySend(online, screen, "ERASE", "FREEKB", "CURSOR");
        }

        private void showRow(Listing listing, int index) {
            Row row = listing.rows().get(index);
            String suffix = String.valueOf(index + 1);
            String choice = "CRDSEL" + suffix;
            boolean topRow = index == 0;
            if (!row.isEmpty()) {
                screen.set(choice, listing.choices().substring(index, index + 1));
                screen.set("ACCTNO" + suffix, row.accountId());
                screen.set("CRDNUM" + suffix, row.cardNumber());
                screen.set("CRDSTS" + suffix, row.activeStatus());
            }
            if (!listing.canChoose(index)) {
                screen.attribute(choice, topRow ? Screen.PROTECTED : Screen.LOCKED);
                return;
            }
            screen.attribute(choice, Screen.EDITABLE);
            if (listing.wrongChoices().contains(index)) {
                screen.colour(choice, Screen.RED);
                // Source defect, kept: a wrong choice in the top row does not get the cursor
                if (!topRow) {
                    screen.cursorAt(choice);
                }
            }
        }

        private void showFilter(String field, String value, boolean wrong) {
            if (value != null) {
                screen.set(field, value);
                screen.attribute(field, Screen.EDITABLE);
            }
            if (wrong) {
                screen.colour(field, Screen.RED);
                screen.cursorAt(field);
            }
        }

        @Override
        public void startBrowse(String cardNumber) {
            online.startBrowse(files.cards, cardNumber);
        }

        @Override
        public FileAnswer readNext(String cardNumber) {
            return online.readNext(files.cards, cardNumber);
        }

        @Override
        public FileAnswer readPrevious(String cardNumber) {
            return online.readPrevious(files.cards, cardNumber);
        }

        @Override
        public void endBrowse() {
            online.endBrowse(files.cards);
        }

        @Override
        public void leave(String program, Session session) {
            online.transferPlainTo(program, session);
        }
    }

    // ---- entry points for callers that hold the COMMAREA as an object ----

    public Object handleTransaction(String transid, CocrdlicCommarea request) {
        return entry.transaction(transid, request);
    }

    public Object handleTransaction(String transid, CocrdlicCommarea request, byte[] area) {
        return entry.transaction(transid, request, area);
    }

    public CocrdlicCommarea handleLink(CocrdlicCommarea request) {
        return entry.link(request);
    }

    public CocrdlicCommarea handleLink(CocrdlicCommarea request, byte[] area) {
        return entry.link(request, area);
    }

    public byte[] lastAnswerBytes() {
        return entry.lastAnswerBytes();
    }

    public byte[] lastLinkBytes() {
        return entry.lastLinkBytes();
    }
}
