package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cardview.CardView;
import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.CocrdslcCommarea;
import com.gitgalaxy.modernized.dto.screen.CcrdslaScreen;
import com.gitgalaxy.modernized.online.Card;
import com.gitgalaxy.modernized.online.CardDemoFiles;
import com.gitgalaxy.modernized.online.Entry;
import com.gitgalaxy.modernized.online.FieldCheck;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.OnlineTask;
import com.gitgalaxy.modernized.online.Screen;
import com.gitgalaxy.modernized.online.ScreenMap;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.SessionLayout;

import org.springframework.stereotype.Service;

/** COCRDSLC (transaction CCDL): the CICS side of the card detail screen. The rules are in {@link CardView}. */
@Service
public class CocrdslcService {

    private static final SessionLayout<CocrdslcCommarea> SESSION = SessionLayout.nested(CocrdslcCommarea.class,
            CocrdslcCommarea::new, "carddemoCommarea", "wsThisProgcommarea.caFromProgram:8",
            "wsThisProgcommarea.caFromTranid:4");
    private static final int RETURNED = 2000;
    private static final ScreenMap MAP = new ScreenMap(CcrdslaScreen.MAP, CcrdslaScreen.MAPSET, CcrdslaScreen.LAYOUT,
            CcrdslaScreen.class, CcrdslaScreen::fromValues);

    private final CardDemoFiles files;
    private final Entry entry = new Entry(CardView.PROGRAM, this::runTask);

    public CocrdslcService(CardDemoFiles files) {
        this.files = files;
    }

    public void runTask(CicsTask task) {
        OnlineTask.run(task, SESSION, online -> {
            online.onAbend(() -> online.reportAbend("", CardView.PROGRAM, ""));
            Session session = online.isFirst() ? new Session() : online.session();
            new CardView(new CardViewTerminal(online), session).turn(online.foldedKey());
            online.returnTo(CardView.TRANSACTION, session, RETURNED);
        }, SessionLayout.PLAIN);
    }

    private final class CardViewTerminal implements CardView.Terminal {
        private final OnlineTask online;
        private final Screen screen = new Screen();

        CardViewTerminal(OnlineTask online) {
            this.online = online;
        }

        @Override
        public CardView.SearchKeys receive() {
            MAP.receive(online, screen);
            return new CardView.SearchKeys(screen.get("ACCTSID", 11), screen.get("CARDSID", 16));
        }

        @Override
        public void show(CardView.Page page) {
            screen.clear();
            screen.header(CardView.TRANSACTION, CardView.PROGRAM, online.now());
            key("ACCTSID", page.accountId(), page.accountCheck(), page);
            key("CARDSID", page.cardNumber(), page.cardCheck(), page);
            boolean onlyCardWrong = page.accountCheck() == FieldCheck.VALID && page.cardCheck() != FieldCheck.VALID;
            screen.cursorAt(onlyCardWrong ? "CARDSID" : "ACCTSID");
            if (page.card() != null) {
                card(page.card());
            }
            screen.set("INFOMSG", page.card() != null ? "   Displaying requested details"
                    : "Please enter Account and Card Number");
            screen.colour("INFOMSG", Screen.NEUTRAL);
            screen.set("ERRMSG", page.message());
            MAP.trySend(online, screen, "ERASE", "FREEKB", "CURSOR");
        }

        /** A key the user has to correct is red; a missing one is marked with a star, once they have searched. */
        private void key(String field, String value, FieldCheck check, CardView.Page page) {
            boolean missing = check == FieldCheck.BLANK && page.searched();
            if (missing) {
                screen.set(field, "*");
            } else if (value != null) {
                screen.set(field, value);
            }
            screen.attribute(field, page.keysLocked() ? Screen.PROTECTED : Screen.EDITABLE);
            if (missing || check == FieldCheck.WRONG) {
                screen.colour(field, Screen.RED);
            }
        }

        private void card(Card card) {
            screen.set("CRDNAME", card.embossedName());
            screen.set("CRDSTCD", card.activeStatus());
            screen.set("EXPMON", card.expiryMonth());
            screen.set("EXPYEAR", card.expiryYear());
        }

        @Override
        public FileAnswer readCard(String cardNumber) {
            return online.read(files.cards, cardNumber);
        }

        @Override
        public void leave(Session session) {
            online.transferPlainTo(session.toProgram, session);
        }

        @Override
        public void giveUp(String message) {
            online.giveUp(CardView.PROGRAM, message);
        }
    }

    // ---- entry points for callers that hold the COMMAREA as an object ----

    public Object handleTransaction(String transid, CocrdslcCommarea request) {
        return entry.transaction(transid, request);
    }

    public Object handleTransaction(String transid, CocrdslcCommarea request, byte[] area) {
        return entry.transaction(transid, request, area);
    }

    public CocrdslcCommarea handleLink(CocrdslcCommarea request) {
        return entry.link(request);
    }

    public CocrdslcCommarea handleLink(CocrdslcCommarea request, byte[] area) {
        return entry.link(request, area);
    }

    public byte[] lastAnswerBytes() {
        return entry.lastAnswerBytes();
    }

    public byte[] lastLinkBytes() {
        return entry.lastLinkBytes();
    }
}
