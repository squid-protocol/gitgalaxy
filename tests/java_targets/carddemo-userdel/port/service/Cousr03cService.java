package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.Cousr03cCarddemoCommarea;
import com.gitgalaxy.modernized.dto.screen.Cousr3aScreen;
import com.gitgalaxy.modernized.online.CardDemoFiles;
import com.gitgalaxy.modernized.online.Entry;
import com.gitgalaxy.modernized.online.OnlineTask;
import com.gitgalaxy.modernized.online.ScreenMap;
import com.gitgalaxy.modernized.online.SessionLayout;
import com.gitgalaxy.modernized.online.UserListPosition;
import com.gitgalaxy.modernized.online.UserScreen;
import com.gitgalaxy.modernized.userdelete.UserDelete;

import org.springframework.stereotype.Service;

/** COUSR03C (transaction CU03): the CICS side of deleting a user. The rules are in {@link UserDelete}. */
@Service
public class Cousr03cService {

    private static final SessionLayout<Cousr03cCarddemoCommarea> SESSION = SessionLayout.of(
            Cousr03cCarddemoCommarea.class, Cousr03cCarddemoCommarea::new, UserListPosition.layout("cdemoCu03"));
    private static final ScreenMap MAP = new ScreenMap(Cousr3aScreen.MAP, Cousr3aScreen.MAPSET, Cousr3aScreen.LAYOUT,
            Cousr3aScreen.class, Cousr3aScreen::fromValues);

    private final CardDemoFiles files;
    private final Entry entry = new Entry(UserDelete.PROGRAM, this::runTask);

    public Cousr03cService(CardDemoFiles files) {
        this.files = files;
    }

    public void runTask(CicsTask task) {
        OnlineTask.run(task, SESSION, online -> {
            UserDeleteScreen screen = new UserDeleteScreen(online);
            screen.run(new UserDelete(screen), UserListPosition.newSession());
        });
    }

    private final class UserDeleteScreen extends UserScreen implements UserDelete.Terminal {

        UserDeleteScreen(OnlineTask online) {
            super(online, MAP, UserDelete.TRANSACTION, UserDelete.PROGRAM, files.users, UserDelete.ID_FIELD);
        }
    }

    // ---- entry points for callers that hold the COMMAREA as an object ----

    public Object handleTransaction(String transid, Cousr03cCarddemoCommarea request) {
        return entry.transaction(transid, request);
    }

    public Object handleTransaction(String transid, Cousr03cCarddemoCommarea request, byte[] area) {
        return entry.transaction(transid, request, area);
    }

    public Cousr03cCarddemoCommarea handleLink(Cousr03cCarddemoCommarea request) {
        return entry.link(request);
    }

    public Cousr03cCarddemoCommarea handleLink(Cousr03cCarddemoCommarea request, byte[] area) {
        return entry.link(request, area);
    }

    public byte[] lastAnswerBytes() {
        return entry.lastAnswerBytes();
    }

    public byte[] lastLinkBytes() {
        return entry.lastLinkBytes();
    }
}
