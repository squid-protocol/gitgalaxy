package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.CarddemoCommarea;
import com.gitgalaxy.modernized.dto.screen.Comen1aScreen;
import com.gitgalaxy.modernized.mainmenu.MainMenu;
import com.gitgalaxy.modernized.online.Entry;
import com.gitgalaxy.modernized.online.MenuScreen;
import com.gitgalaxy.modernized.online.OnlineTask;
import com.gitgalaxy.modernized.online.ScreenMap;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.SessionLayout;

import org.springframework.stereotype.Service;

/** COMEN01C (transaction CM00): the CICS side of the main menu. The rules are in {@link MainMenu}. */
@Service
public class Comen01cService {

    private static final ScreenMap MAP = new ScreenMap(Comen1aScreen.MAP, Comen1aScreen.MAPSET, Comen1aScreen.LAYOUT,
            Comen1aScreen.class, Comen1aScreen::fromValues);

    private final Entry entry = new Entry(MainMenu.PROGRAM, this::runTask);

    public void runTask(CicsTask task) {
        OnlineTask.run(task, SessionLayout.PLAIN, online -> {
            MainMenuScreen screen = new MainMenuScreen(online);
            screen.run(new MainMenu(screen));
        });
    }

    private static final class MainMenuScreen extends MenuScreen implements MainMenu.Terminal {

        MainMenuScreen(OnlineTask online) {
            super(online, MAP, MainMenu.TRANSACTION, MainMenu.PROGRAM);
        }

        @Override
        public boolean isInstalled(String program) {
            return online.isInstalled(program);
        }

        /** Never comes back: this program does not expect a missing program, so the task abends. */
        @Override
        public void start(String program, Session session) {
            online.transferTo(program, session);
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
