package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.Cousr00cCarddemoCommarea;
import com.gitgalaxy.modernized.dto.screen.Cousr0aScreen;
import com.gitgalaxy.modernized.online.CardDemoFiles;
import com.gitgalaxy.modernized.online.ConversationScreen;
import com.gitgalaxy.modernized.online.Entry;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.OnlineTask;
import com.gitgalaxy.modernized.online.Pager;
import com.gitgalaxy.modernized.online.ScreenMap;
import com.gitgalaxy.modernized.online.SessionLayout;
import com.gitgalaxy.modernized.online.Text;
import com.gitgalaxy.modernized.online.User;
import com.gitgalaxy.modernized.online.UserListPosition;
import com.gitgalaxy.modernized.userlist.UserList;

import java.util.List;
import java.util.stream.IntStream;

import org.springframework.stereotype.Service;

/** COUSR00C (transaction CU00): the CICS side of the user list. The rules are in {@link UserList}. */
@Service
public class Cousr00cService {

    private static final SessionLayout<Cousr00cCarddemoCommarea> SESSION = SessionLayout.of(
            Cousr00cCarddemoCommarea.class, Cousr00cCarddemoCommarea::new, UserListPosition.layout("cdemoCu00"));
    private static final ScreenMap MAP = new ScreenMap(Cousr0aScreen.MAP, Cousr0aScreen.MAPSET, Cousr0aScreen.LAYOUT,
            Cousr0aScreen.class, Cousr0aScreen::fromValues);

    private final CardDemoFiles files;
    private final Entry entry = new Entry(UserList.PROGRAM, this::runTask);

    public Cousr00cService(CardDemoFiles files) {
        this.files = files;
    }

    public void runTask(CicsTask task) {
        OnlineTask.run(task, SESSION, online -> {
            UserListScreen screen = new UserListScreen(online);
            screen.run(new UserList(screen), UserListPosition.newSession());
        });
    }

    private final class UserListScreen extends ConversationScreen implements UserList.Terminal {
        private static final String SEARCH = "USRIDIN";

        UserListScreen(OnlineTask online) {
            super(online, MAP, UserList.TRANSACTION, UserList.PROGRAM);
        }

        @Override
        public List<UserList.Row> rows() {
            return IntStream.rangeClosed(1, Pager.ROWS).mapToObj(row -> new UserList.Row(
                    screen.get("SEL" + Text.digits(row, 4), 1), screen.get(field("USRID", row), 8))).toList();
        }

        @Override
        public String typedSearch() {
            return screen.get(SEARCH, 8);
        }

        @Override
        public String key() {
            return online.key();
        }

        @Override
        public void clearRows() {
            for (int row = 1; row <= Pager.ROWS; row++) {
                fillInRow(row, User.withId(""));
            }
        }

        @Override
        public void fillInRow(int row, String record) {
            fillInRow(row, User.parse(record));
        }

        private void fillInRow(int row, User user) {
            screen.set(field("USRID", row), user.id());
            screen.set(field("FNAME", row), user.firstName());
            screen.set(field("LNAME", row), user.lastName());
            screen.set(field("UTYPE", row), user.type());
        }

        private static String field(String name, int row) {
            return name + Text.digits(row, 2);
        }

        @Override
        public void fillInPageNumber(String page) {
            screen.set("PAGENUM", page);
        }

        @Override
        public void clearSearch() {
            screen.set(SEARCH, "");
        }

        @Override
        public void show(String message) {
            show(message, SEARCH);
        }

        @Override
        public void showOver(String message) {
            send(message, SEARCH, "CURSOR");
        }

        @Override
        public FileAnswer startBrowse(String id) {
            return online.startBrowse(files.users, id);
        }

        @Override
        public FileAnswer readNext(String id) {
            return online.readNext(files.users, id);
        }

        @Override
        public FileAnswer readPrevious(String id) {
            return online.readPrevious(files.users, id);
        }

        @Override
        public void endBrowse() {
            online.endBrowse(files.users);
        }
    }

    // ---- entry points for callers that hold the COMMAREA as an object ----

    public Object handleTransaction(String transid, Cousr00cCarddemoCommarea request) {
        return entry.transaction(transid, request);
    }

    public Object handleTransaction(String transid, Cousr00cCarddemoCommarea request, byte[] area) {
        return entry.transaction(transid, request, area);
    }

    public Cousr00cCarddemoCommarea handleLink(Cousr00cCarddemoCommarea request) {
        return entry.link(request);
    }

    public Cousr00cCarddemoCommarea handleLink(Cousr00cCarddemoCommarea request, byte[] area) {
        return entry.link(request, area);
    }

    public byte[] lastAnswerBytes() {
        return entry.lastAnswerBytes();
    }

    public byte[] lastLinkBytes() {
        return entry.lastLinkBytes();
    }
}
