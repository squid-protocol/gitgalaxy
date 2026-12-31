package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.Cousr02cCarddemoCommarea;
import com.gitgalaxy.modernized.dto.screen.Cousr2aScreen;
import com.gitgalaxy.modernized.online.CardDemoFiles;
import com.gitgalaxy.modernized.online.Entry;
import com.gitgalaxy.modernized.online.OnlineTask;
import com.gitgalaxy.modernized.online.ScreenMap;
import com.gitgalaxy.modernized.online.SessionLayout;
import com.gitgalaxy.modernized.online.UserListPosition;
import com.gitgalaxy.modernized.online.UserScreen;
import com.gitgalaxy.modernized.userupdate.UserUpdate;

import org.springframework.stereotype.Service;

/** COUSR02C (transaction CU02): the CICS side of changing a user. The rules are in {@link UserUpdate}. */
@Service
public class Cousr02cService {

    private static final SessionLayout<Cousr02cCarddemoCommarea> SESSION = SessionLayout.of(
            Cousr02cCarddemoCommarea.class, Cousr02cCarddemoCommarea::new, UserListPosition.layout("cdemoCu02"));
    private static final ScreenMap MAP = new ScreenMap(Cousr2aScreen.MAP, Cousr2aScreen.MAPSET, Cousr2aScreen.LAYOUT,
            Cousr2aScreen.class, Cousr2aScreen::fromValues);

    private final CardDemoFiles files;
    private final Entry entry = new Entry(UserUpdate.PROGRAM, this::runTask);

    public Cousr02cService(CardDemoFiles files) {
        this.files = files;
    }

    public void runTask(CicsTask task) {
        OnlineTask.run(task, SESSION, online -> {
            UserUpdateScreen screen = new UserUpdateScreen(online);
            screen.run(new UserUpdate(screen), UserListPosition.newSession());
        });
    }

    private final class UserUpdateScreen extends UserScreen implements UserUpdate.Terminal {

        UserUpdateScreen(OnlineTask online) {
            super(online, MAP, UserUpdate.TRANSACTION, UserUpdate.PROGRAM, files.users, UserUpdate.ID_FIELD);
        }
    }

    // ---- entry points for callers that hold the COMMAREA as an object ----

    public Object handleTransaction(String transid, Cousr02cCarddemoCommarea request) {
        return entry.transaction(transid, request);
    }

    public Object handleTransaction(String transid, Cousr02cCarddemoCommarea request, byte[] area) {
        return entry.transaction(transid, request, area);
    }

    public Cousr02cCarddemoCommarea handleLink(Cousr02cCarddemoCommarea request) {
        return entry.link(request);
    }

    public Cousr02cCarddemoCommarea handleLink(Cousr02cCarddemoCommarea request, byte[] area) {
        return entry.link(request, area);
    }

    public byte[] lastAnswerBytes() {
        return entry.lastAnswerBytes();
    }

    public byte[] lastLinkBytes() {
        return entry.lastLinkBytes();
    }
}
