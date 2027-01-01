package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.accountdisplay.AccountDisplay;
import com.gitgalaxy.modernized.accountdisplay.AccountScreen;
import com.gitgalaxy.modernized.bank.AreaLayout;
import com.gitgalaxy.modernized.bank.BankTask;
import com.gitgalaxy.modernized.bank.Commareas;
import com.gitgalaxy.modernized.bank.Entry;
import com.gitgalaxy.modernized.bank.Incident;
import com.gitgalaxy.modernized.bank.ScreenMap;
import com.gitgalaxy.modernized.bank.Text;
import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.Bnk1dacWsCommArea;
import com.gitgalaxy.modernized.dto.contract.DelaccDfhcommarea;
import com.gitgalaxy.modernized.dto.contract.InqaccDfhcommarea;
import com.gitgalaxy.modernized.dto.screen.Bnk1daScreen;

import org.springframework.stereotype.Service;

/** BNK1DAC, transaction ODAC: the screen that displays an account and deletes it. */
@Service
public class Bnk1dacService {

    private static final String TRANSACTION = "ODAC";
    private static final String MAIN_MENU = "OMEN";
    private static final String ABEND = "HBNK";
    private static final ScreenMap MAP = new ScreenMap(Bnk1daScreen.MAP, Bnk1daScreen.MAPSET, Bnk1daScreen.LAYOUT,
            Bnk1daScreen.class, Bnk1daScreen::fromValues);
    private static final AreaLayout<Bnk1dacWsCommArea> KEPT = AreaLayout.of(Bnk1dacWsCommArea.class,
            Bnk1dacWsCommArea::new, "wsCommEye:4", "wsCommCustno:10", "wsCommScode:6", "wsCommAccno:#8",
            "wsCommAccType:8", "wsCommIntRate:#6.2", "wsCommOpened:#8", "wsCommOverdraft:#8", "wsCommLastStmtDt:#8",
            "wsCommNextStmtDt:#8", "wsCommAvailBal:s12.2", "wsCommActualBal:s12.2", "wsCommSuccess:1",
            "wsCommFailCd:1", "wsCommDelSuccess:1", "wsCommDelFailCd:1");

    private final Entry entry = new Entry("BNK1DAC", this::runTask);

    public void runTask(CicsTask task) {
        BankTask.converse(task, "BNK1DAC", KEPT, this::step);
    }

    private void step(BankTask task, Bnk1dacWsCommArea kept) {
        InqaccDfhcommarea found = null;
        if (kept == null) {
            AccountScreen screen = AccountScreen.empty();
            screen.askForNumber();
            task.send(MAP, screen.fields(), ABEND, "SM010 - SEND MAP ERASE FAIL.", "ERASE");
        } else {
            found = answer(task, kept);
        }
        task.returnTo(TRANSACTION, KEPT, keep(found), ABEND, "A010 - RETURN TRANSID(ODAC) FAIL.");
    }

    /** Does what the key asks for; answers the account an inquiry found. */
    private InqaccDfhcommarea answer(BankTask task, Bnk1dacWsCommArea kept) {
        switch (task.key()) {
            case "PA1", "PA2", "PA3" -> { }
            case "PF3" -> task.startAtOnce(MAIN_MENU);
            case "PF12" -> {
                task.sendText("Session Ended", ABEND, "STM010 - SEND TEXT FAIL.");
                task.end();
            }
            case "CLEAR" -> {
                task.clearScreen();
                task.end();
            }
            case "ENTER" -> {
                AccountScreen screen = receive(task);
                InqaccDfhcommarea found = new AccountDisplay(new Services(task)).inquire(screen);
                update(task, screen);
                return found;
            }
            case "PF5" -> {
                AccountScreen screen = receive(task);
                new AccountDisplay(new Services(task)).delete(screen, holdsAccount(kept));
                update(task, screen);
            }
            default -> {
                AccountScreen screen = AccountScreen.empty();
                screen.message("Invalid key pressed.");
                screen.askForNumber();
                update(task, screen);
            }
        }
        return null;
    }

    private static AccountScreen receive(BankTask task) {
        return new AccountScreen(task.receive(MAP, ABEND, "RM010 - RECEIVE MAP FAIL."));
    }

    private static void update(BankTask task, AccountScreen screen) {
        task.send(MAP, screen.fields(), ABEND, "SM010 - SEND MAP DATAONLY ALARM FAIL.", "DATAONLY", "ALARM");
    }

    private static boolean holdsAccount(Bnk1dacWsCommArea kept) {
        boolean noSortCode = Text.isZeros(kept.getWsCommScode()) || Text.isUnsent(kept.getWsCommScode());
        return !noSortCode && !Integer.valueOf(0).equals(kept.getWsCommAccno());
    }

    /** What the next step gets to see: the account just found, or nothing. */
    private static Bnk1dacWsCommArea keep(InqaccDfhcommarea found) {
        Bnk1dacWsCommArea kept = new Bnk1dacWsCommArea();
        if (found != null && found.getInqaccEye().equals("ACCT")) {
            kept.setWsCommEye(found.getInqaccEye());
            kept.setWsCommCustno(Text.digits(found.getInqaccCustno(), 10));
            kept.setWsCommScode(Text.digits(found.getInqaccScode(), 6));
            kept.setWsCommAccno(found.getInqaccAccno());
            kept.setWsCommAccType(found.getInqaccAccType());
            kept.setWsCommIntRate(found.getInqaccIntRate());
            kept.setWsCommOpened(found.getInqaccOpened());
            kept.setWsCommOverdraft(found.getInqaccOverdraft());
            kept.setWsCommLastStmtDt(found.getInqaccLastStmtDt());
            kept.setWsCommNextStmtDt(found.getInqaccNextStmtDt());
            kept.setWsCommAvailBal(found.getInqaccAvailBal());
            kept.setWsCommActualBal(found.getInqaccActualBal());
            kept.setWsCommSuccess(found.getInqaccSuccess());
        }
        return kept;
    }

    /** INQACC and DELACC, called in this task. */
    private record Services(BankTask task) implements AccountDisplay.Accounts {

        @Override
        public InqaccDfhcommarea inquire(int number) {
            InqaccDfhcommarea request = new InqaccDfhcommarea();
            request.setInqaccAccno(number);
            int response = task.link("INQACC", Commareas.INQUIRE_ACCOUNT, request);
            if (response != 0) {
                task.report(Incident.ofCommand(ABEND, response, task.linkReason(), "GAD010  - LINK INQACC FAIL."));
                task.abend(ABEND);
            }
            return request;
        }

        /** A failed call abends without a word in the abend log, unlike every other failure here. */
        @Override
        public DelaccDfhcommarea delete(int number) {
            DelaccDfhcommarea request = new DelaccDfhcommarea();
            request.setParmsSubpgmAccno(number);
            if (task.link("DELACC", Commareas.DELETE_ACCOUNT, request) != 0) {
                task.abend(ABEND);
            }
            return request;
        }
    }

    public Bnk1dacWsCommArea handleTransaction(String transid, Bnk1dacWsCommArea request) {
        return (Bnk1dacWsCommArea) entry.transaction(transid, request);
    }

    public Bnk1dacWsCommArea handleTransaction(String transid, Bnk1dacWsCommArea request, byte[] area) {
        return (Bnk1dacWsCommArea) entry.transaction(transid, request, area);
    }

    /** The bytes the last {@code handleTransaction} with bytes passed on (null: none). */
    public byte[] lastAnswerBytes() {
        return entry.lastAnswerBytes();
    }
}
