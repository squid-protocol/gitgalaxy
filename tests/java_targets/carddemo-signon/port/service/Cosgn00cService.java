package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.CarddemoCommarea;
import com.gitgalaxy.modernized.dto.screen.Cosgn0aScreen;
import com.gitgalaxy.modernized.online.CardDemoFiles;
import com.gitgalaxy.modernized.online.Entry;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.OnlineTask;
import com.gitgalaxy.modernized.online.Screen;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.SessionLayout;
import com.gitgalaxy.modernized.online.Text;
import com.gitgalaxy.modernized.signon.SignOn;

import org.springframework.stereotype.Service;

/** COSGN00C (transaction CC00): the CICS side of the sign-on screen. The rules are in {@link SignOn}. */
@Service
public class Cosgn00cService {

    private static final SessionLayout<CarddemoCommarea> SESSION =
            SessionLayout.of(CarddemoCommarea.class, CarddemoCommarea::new);
    private static final int MESSAGE = 80;

    private final CardDemoFiles files;
    private final Entry entry = new Entry(SignOn.PROGRAM, this::runTask);

    public Cosgn00cService(CardDemoFiles files) {
        this.files = files;
    }

    public void runTask(CicsTask task) {
        OnlineTask.run(task, SESSION, online -> {
            SignOnScreen screen = new SignOnScreen(online);
            if (online.isFirst()) {
                screen.showEmpty();
                online.returnTo(SignOn.TRANSACTION, new Session());
            }
            online.returnTo(SignOn.TRANSACTION, new SignOn(screen).turn(online.key()));
        });
    }

    private final class SignOnScreen implements SignOn.Terminal {
        private final OnlineTask online;
        private final Screen screen = new Screen();

        SignOnScreen(OnlineTask online) {
            this.online = online;
        }

        void showEmpty() {
            screen.clear();
            show("", "USERID");
        }

        @Override
        public SignOn.Credentials receive() {
            online.receive(screen, Cosgn0aScreen.MAP, Cosgn0aScreen.MAPSET, Cosgn0aScreen.LAYOUT, Cosgn0aScreen.class);
            return new SignOn.Credentials(screen.get("USERID", 8), screen.get("PASSWD", 8));
        }

        @Override
        public void show(String message, String cursor) {
            screen.header(SignOn.TRANSACTION, SignOn.PROGRAM, online.now());
            screen.set("APPLID", online.applicationId());
            // the region's name is four characters; the rest of the field keeps what it held
            screen.set("SYSID", online.systemId() + screen.get("SYSID", 8).substring(online.systemId().length()));
            screen.set("ERRMSG", message);
            if (cursor != null) {
                screen.cursorAt(cursor);
            }
            online.send(screen, Cosgn0aScreen.MAP, Cosgn0aScreen.MAPSET, Cosgn0aScreen.LAYOUT,
                    Cosgn0aScreen::fromValues, "ERASE", "CURSOR");
        }

        @Override
        public void sayGoodbye(String message) {
            online.sendText(Text.fit(message, MESSAGE), "ERASE", "FREEKB");
            online.end();
        }

        @Override
        public FileAnswer readUser(String userId) {
            return online.read(files.users, userId);
        }

        @Override
        public void openMenu(String program, Session session) {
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
