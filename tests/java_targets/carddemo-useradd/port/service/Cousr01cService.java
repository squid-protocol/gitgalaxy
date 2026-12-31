package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.CarddemoCommarea;
import com.gitgalaxy.modernized.dto.screen.Cousr1aScreen;
import com.gitgalaxy.modernized.online.CardDemoFiles;
import com.gitgalaxy.modernized.online.Entry;
import com.gitgalaxy.modernized.online.OnlineTask;
import com.gitgalaxy.modernized.online.ScreenMap;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.SessionLayout;
import com.gitgalaxy.modernized.online.UserScreen;
import com.gitgalaxy.modernized.useradd.UserAdd;

import org.springframework.stereotype.Service;

/** COUSR01C (transaction CU01): the CICS side of adding a user. The rules are in {@link UserAdd}. */
@Service
public class Cousr01cService {

    private static final ScreenMap MAP = new ScreenMap(Cousr1aScreen.MAP, Cousr1aScreen.MAPSET, Cousr1aScreen.LAYOUT,
            Cousr1aScreen.class, Cousr1aScreen::fromValues);

    private final CardDemoFiles files;
    private final Entry entry = new Entry(UserAdd.PROGRAM, this::runTask);

    public Cousr01cService(CardDemoFiles files) {
        this.files = files;
    }

    public void runTask(CicsTask task) {
        OnlineTask.run(task, SessionLayout.PLAIN, online -> {
            UserAddScreen screen = new UserAddScreen(online);
            screen.run(new UserAdd(screen), new Session());
        });
    }

    private final class UserAddScreen extends UserScreen implements UserAdd.Terminal {

        UserAddScreen(OnlineTask online) {
            super(online, MAP, UserAdd.TRANSACTION, UserAdd.PROGRAM, files.users, UserAdd.ID_FIELD);
        }
    }

    // ---- entry points for callers that hold the COMMAREA as an object ----

    public Object handleTransaction(String transid, CarddemoCommarea request) {
        return entry.transaction(transid, request);
    }

    public Object handleTransaction(String transid, CarddemoCommarea request, byte[] area) {
        return entry.transaction(transid, request, area);
    }

    public CarddemoCommarea handleLink(CarddemoCommarea request) {
        return entry.link(request);
    }

    public CarddemoCommarea handleLink(CarddemoCommarea request, byte[] area) {
        return entry.link(request, area);
    }

    public byte[] lastAnswerBytes() {
        return entry.lastAnswerBytes();
    }

    public byte[] lastLinkBytes() {
        return entry.lastLinkBytes();
    }
}
