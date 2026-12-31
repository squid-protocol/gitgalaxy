package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cardupdate.CardUpdate;
import com.gitgalaxy.modernized.cardupdate.Details;
import com.gitgalaxy.modernized.cardupdate.Page;
import com.gitgalaxy.modernized.cardupdate.Page.Field;
import com.gitgalaxy.modernized.cardupdate.Stage;
import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.CocrdupcCommarea;
import com.gitgalaxy.modernized.dto.screen.CcrdupaScreen;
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

import java.util.Map;

import org.springframework.stereotype.Service;

/** COCRDUPC (transaction CCUP): the CICS side of the card update. The rules are in {@link CardUpdate}. */
@Service
public class CocrdupcService {

    private static final String STATE = "wsThisProgcommarea.";
    private static final SessionLayout<CocrdupcCommarea> SESSION = SessionLayout.nested(CocrdupcCommarea.class,
            CocrdupcCommarea::new, "carddemoCommarea",
            STATE + "ccupChangeAction:1",
            STATE + "ccupOldAcctid:11", STATE + "ccupOldCardid:16", STATE + "ccupOldCvvCd:3",
            STATE + "ccupOldCrdname:50", STATE + "ccupOldExpyear:4", STATE + "ccupOldExpmon:2",
            STATE + "ccupOldExpday:2", STATE + "ccupOldCrdstcd:1",
            STATE + "ccupNewAcctid:11", STATE + "ccupNewCardid:16", STATE + "ccupNewCvvCd:3",
            STATE + "ccupNewCrdname:50", STATE + "ccupNewExpyear:4", STATE + "ccupNewExpmon:2",
            STATE + "ccupNewExpday:2", STATE + "ccupNewCrdstcd:1",
            STATE + "cardUpdateNum:16", STATE + "cardUpdateAcctId:#11", STATE + "cardUpdateCvvCd:#3",
            STATE + "cardUpdateEmbossedName:50", STATE + "cardUpdateExpiraionDate:10",
            STATE + "cardUpdateActiveStatus:1", ":59");
    private static final int RETURNED = 2000;
    private static final ScreenMap MAP = new ScreenMap(CcrdupaScreen.MAP, CcrdupaScreen.MAPSET, CcrdupaScreen.LAYOUT,
            CcrdupaScreen.class, CcrdupaScreen::fromValues);
    private static final Map<Field, String> NAMES = Map.of(Field.ACCOUNT, "ACCTSID", Field.CARD_NUMBER, "CARDSID",
            Field.NAME, "CRDNAME", Field.ACTIVE_STATUS, "CRDSTCD", Field.EXPIRY_MONTH, "EXPMON",
            Field.EXPIRY_YEAR, "EXPYEAR", Field.EXPIRY_DAY, "EXPDAY");

    private final CardDemoFiles files;
    private final Entry entry = new Entry(CardUpdate.PROGRAM, this::runTask);

    public CocrdupcService(CardDemoFiles files) {
        this.files = files;
    }

    public void runTask(CicsTask task) {
        OnlineTask.run(task, SESSION, online -> {
            online.onAbend(() -> online.reportAbend("", CardUpdate.PROGRAM, "", "ERASE"));
            Session session = online.isFirst() ? new Session() : online.session();
            new CardUpdate(new CardUpdateTerminal(online), session).turn(online.foldedKey());
            online.returnTo(CardUpdate.TRANSACTION, session, RETURNED);
        }, SessionLayout.PLAIN);
    }

    private final class CardUpdateTerminal implements CardUpdate.Terminal {
        private final OnlineTask online;
        private final Screen screen = new Screen();

        CardUpdateTerminal(OnlineTask online) {
            this.online = online;
        }

        @Override
        public Details receive() {
            MAP.receive(online, screen);
            return new Details(screen.get("ACCTSID", 11), screen.get("CARDSID", 16), "   ", screen.get("CRDNAME", 50),
                    screen.get("EXPYEAR", 4), screen.get("EXPMON", 2), screen.get("EXPDAY", 2),
                    screen.get("CRDSTCD", 1));
        }

        @Override
        public void show(Page page) {
            screen.clear();
            screen.header(CardUpdate.TRANSACTION, CardUpdate.PROGRAM, online.now());
            page.values().forEach((field, value) -> screen.set(NAMES.get(field), value));
            page.marked().forEach(this::mark);
            protect(page.stage());
            screen.cursorAt(NAMES.get(page.cursor()));
            screen.colour("EXPDAY", Screen.DARK);
            screen.set("INFOMSG", page.stage().prompt());
            screen.attribute("INFOMSG", Screen.BRIGHT);
            if (page.stage() == Stage.TO_CONFIRM) {
                screen.attribute("FKEYSC", Screen.BRIGHT);
            }
            screen.set("ERRMSG", page.message());
            MAP.trySend(online, screen, "ERASE", "FREEKB", "CURSOR");
        }

        private void mark(Field field, FieldCheck check) {
            screen.colour(NAMES.get(field), Screen.RED);
            if (check == FieldCheck.BLANK) {
                screen.set(NAMES.get(field), "*");
            }
        }

        /** The keys can be typed until a card is found, its details while they can still be changed. */
        private void protect(Stage stage) {
            boolean keys = stage == Stage.NO_CARD_YET || stage == Stage.LOCK_FAILED || stage == Stage.SAVE_FAILED;
            boolean details = stage == Stage.SHOWN || stage == Stage.CHANGES_REFUSED;
            for (Field field : Field.values()) {
                boolean editable = field == Field.ACCOUNT || field == Field.CARD_NUMBER ? keys : details;
                if (field != Field.EXPIRY_DAY) {
                    screen.attribute(NAMES.get(field), editable ? Screen.EDITABLE : Screen.PROTECTED);
                }
            }
        }

        @Override
        public FileAnswer readCard(String cardNumber) {
            return online.read(files.cards, cardNumber);
        }

        @Override
        public FileAnswer readCardForUpdate(String cardNumber) {
            return online.readForUpdate(files.cards, cardNumber);
        }

        @Override
        public FileAnswer rewriteCard(Card card) {
            return online.rewrite(files.cards, card.format());
        }

        @Override
        public void leave(Session session) {
            online.commit();
            online.transferPlainTo(session.toProgram, session);
        }

        @Override
        public void abend(String code, String message) {
            online.reportAbend(code, CardUpdate.PROGRAM, message, "ERASE");
        }
    }

    // ---- entry points for callers that hold the COMMAREA as an object ----

    public Object handleTransaction(String transid, CocrdupcCommarea request) {
        return entry.transaction(transid, request);
    }

    public Object handleTransaction(String transid, CocrdupcCommarea request, byte[] area) {
        return entry.transaction(transid, request, area);
    }

    public CocrdupcCommarea handleLink(CocrdupcCommarea request) {
        return entry.link(request);
    }

    public CocrdupcCommarea handleLink(CocrdupcCommarea request, byte[] area) {
        return entry.link(request, area);
    }

    public byte[] lastAnswerBytes() {
        return entry.lastAnswerBytes();
    }

    public byte[] lastLinkBytes() {
        return entry.lastLinkBytes();
    }
}
