package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.CarddemoCommarea;
import com.gitgalaxy.modernized.dto.screen.Coadm1aScreen;
import com.gitgalaxy.modernized.adminmenu.AdministratorMenu;
import com.gitgalaxy.modernized.online.Entry;
import com.gitgalaxy.modernized.online.MenuScreen;
import com.gitgalaxy.modernized.online.OnlineTask;
import com.gitgalaxy.modernized.online.ScreenMap;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.SessionLayout;

import org.springframework.stereotype.Service;

/** COADM01C (transaction CA00): the CICS side of the menu. The rules are in {@link AdministratorMenu}. */
@Service
public class Coadm01cService {

    private static final ScreenMap MAP = new ScreenMap(Coadm1aScreen.MAP, Coadm1aScreen.MAPSET, Coadm1aScreen.LAYOUT,
            Coadm1aScreen.class, Coadm1aScreen::fromValues);

    private final Entry entry = new Entry(AdministratorMenu.PROGRAM, this::runTask);

    public void runTask(CicsTask task) {
        OnlineTask.run(task, SessionLayout.PLAIN, online -> {
            AdministratorMenuScreen screen = new AdministratorMenuScreen(online);
            screen.run(new AdministratorMenu(screen));
        });
    }

    private static final class AdministratorMenuScreen extends MenuScreen {

        AdministratorMenuScreen(OnlineTask online) {
            super(online, MAP, AdministratorMenu.TRANSACTION, AdministratorMenu.PROGRAM);
        }

        @Override
        public void start(String program, Session session) {
            online.transferIfInstalled(program, session);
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
