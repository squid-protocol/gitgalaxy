package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.accountupdate.AccountUpdate;
import com.gitgalaxy.modernized.accountupdate.DateVerdict;
import com.gitgalaxy.modernized.accountupdate.FormField;
import com.gitgalaxy.modernized.accountupdate.Page;
import com.gitgalaxy.modernized.accountupdate.Stage;
import com.gitgalaxy.modernized.call.CobolRef;
import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.CoactupcCommarea;
import com.gitgalaxy.modernized.dto.screen.CactupaScreen;
import com.gitgalaxy.modernized.online.Account;
import com.gitgalaxy.modernized.online.CardDemoFiles;
import com.gitgalaxy.modernized.online.Customer;
import com.gitgalaxy.modernized.online.Entry;
import com.gitgalaxy.modernized.online.FieldCheck;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.Messages;
import com.gitgalaxy.modernized.online.OnlineTask;
import com.gitgalaxy.modernized.online.Screen;
import com.gitgalaxy.modernized.online.ScreenMap;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.SessionLayout;
import com.gitgalaxy.modernized.online.Text;

import java.time.LocalDate;
import java.util.EnumMap;
import java.util.Map;
import java.util.Set;
import java.util.stream.Stream;

import org.springframework.beans.factory.ObjectProvider;
import org.springframework.stereotype.Service;

/** COACTUPC (transaction CAUP): the CICS side of the account update. The rules are in {@link AccountUpdate}. */
@Service
public class CoactupcService {

    private static final String STATE = "wsThisProgcommarea.acup";
    private static final String[] ACCOUNT_ITEMS = {"AcctIdX:11", "ActiveStatus:1", "CurrBal:12", "CreditLimit:12",
        "CashCreditLimit:12", "OpenDate:8", "ExpiraionDate:8", "ReissueDate:8", "CurrCycCredit:12",
        "CurrCycDebit:12", "GroupId:10"};
    private static final String[] CUSTOMER_ITEMS = {"CustIdX:9", "CustFirstName:25", "CustMiddleName:25",
        "CustLastName:25", "CustAddrLine1:50", "CustAddrLine2:50", "CustAddrLine3:50", "CustAddrStateCd:2",
        "CustAddrCountryCd:3", "CustAddrZip:10", "CustPhoneNum1:15", "CustPhoneNum2:15"};
    private static final String[] MORE_CUSTOMER_ITEMS = {"CustGovtIssuedId:20", "CustDobYyyyMmDd:8",
        "CustEftAccountId:10", "CustPriHolderInd:1", "CustFicoScoreX:3"};
    private static final SessionLayout<CoactupcCommarea> SESSION = SessionLayout.nested(CoactupcCommarea.class,
            CoactupcCommarea::new, "carddemoCommarea", state());
    private static final int RETURNED = 2000;
    private static final ScreenMap MAP = new ScreenMap(CactupaScreen.MAP, CactupaScreen.MAPSET, CactupaScreen.LAYOUT,
            CactupaScreen.class, CactupaScreen::fromValues);
    private static final Set<FormField> NEVER_CHANGED = Set.of(FormField.ACCOUNT, FormField.CUSTOMER_ID,
            FormField.COUNTRY);

    private final CardDemoFiles files;
    private final ObjectProvider<CsutldtcService> dateCheck;
    private final Entry entry = new Entry(AccountUpdate.PROGRAM, this::runTask);

    public CoactupcService(CardDemoFiles files, ObjectProvider<CsutldtcService> dateCheck) {
        this.files = files;
        this.dateCheck = dateCheck;
    }

    /** The stage, the details shown and the details entered; these two differ in how they name the security number. */
    private static String[] state() {
        return Stream.of(Stream.of(STATE + "ChangeAction:1"), details("Old", "CustSsnX:9"),
                details("New", "CustSsn1:3", "CustSsn2:2", "CustSsn3:4")).flatMap(items -> items)
                .toArray(String[]::new);
    }

    private static Stream<String> details(String set, String... socialSecurityNumber) {
        return Stream.of(ACCOUNT_ITEMS, CUSTOMER_ITEMS, socialSecurityNumber, MORE_CUSTOMER_ITEMS)
                .flatMap(Stream::of).map(item -> STATE + set + item);
    }

    public void runTask(CicsTask task) {
        OnlineTask.run(task, SESSION, online -> {
            online.onAbend(() -> online.reportAbend("", AccountUpdate.PROGRAM, "", "ERASE"));
            Session session = online.isFirst() ? new Session() : online.session();
            new AccountUpdate(new AccountUpdateTerminal(online), session).turn(online.foldedKey());
            online.returnTo(AccountUpdate.TRANSACTION, session, RETURNED);
        }, SessionLayout.PLAIN);
    }

    private final class AccountUpdateTerminal implements AccountUpdate.Terminal {
        private final OnlineTask online;
        private final Screen screen = new Screen();

        AccountUpdateTerminal(OnlineTask online) {
            this.online = online;
        }

        @Override
        public Map<FormField, String> receive() {
            MAP.receive(online, screen);
            Map<FormField, String> typed = new EnumMap<>(FormField.class);
            for (FormField field : FormField.values()) {
                typed.put(field, screen.get(field.mapName(), field.width()));
            }
            return typed;
        }

        @Override
        public void show(Page page) {
            screen.clear();
            screen.header(AccountUpdate.TRANSACTION, AccountUpdate.PROGRAM, online.now());
            page.values().forEach((field, value) -> screen.set(field.mapName(), value));
            page.marked().forEach(this::mark);
            protect(page.stage());
            showKeys(page.stage());
            screen.cursorAt(page.cursor().mapName());
            screen.set("INFOMSG", page.prompt());
            screen.attribute("INFOMSG", Screen.BRIGHT_LOCKED);
            screen.set("ERRMSG", Text.fit(page.message(), Messages.WIDTH));
            MAP.trySend(online, screen, "ERASE", "FREEKB", "CURSOR");
        }

        private void mark(FormField field, FieldCheck check) {
            screen.colour(field.mapName(), Screen.RED);
            if (check == FieldCheck.BLANK) {
                screen.set(field.mapName(), "*");
            }
        }

        /** The account number can be typed until an account is found, its details while they can still be changed. */
        private void protect(Stage stage) {
            boolean details = stage == Stage.SHOWN || stage == Stage.CHANGES_REFUSED;
            boolean number = !details && stage != Stage.TO_CONFIRM && stage != Stage.SAVED;
            for (FormField field : FormField.values()) {
                boolean editable = field == FormField.ACCOUNT ? number : details && !NEVER_CHANGED.contains(field);
                screen.attribute(field.mapName(), editable ? Screen.EDITABLE : Screen.PROTECTED);
            }
        }

        /** Lights up PF5 when there is something to save, and PF12 when there is something to cancel. */
        private void showKeys(Stage stage) {
            if (stage == Stage.TO_CONFIRM) {
                screen.attribute("FKEY05", Screen.BRIGHT_LOCKED);
            }
            if (stage.canBeCancelled()) {
                screen.attribute("FKEY12", Screen.BRIGHT_LOCKED);
            }
        }

        @Override
        public FileAnswer readCrossReference(String accountId) {
            return online.read(files.crossReferencesByAccount, accountId);
        }

        @Override
        public FileAnswer readAccount(String accountId) {
            return online.read(files.accounts, accountId);
        }

        @Override
        public FileAnswer readCustomer(String customerId) {
            return online.read(files.customers, customerId);
        }

        @Override
        public FileAnswer readAccountForUpdate(String accountId) {
            return online.readForUpdate(files.accounts, accountId);
        }

        @Override
        public FileAnswer readCustomerForUpdate(String customerId) {
            return online.readForUpdate(files.customers, customerId);
        }

        @Override
        public FileAnswer rewriteAccount(Account account) {
            return online.rewrite(files.accounts, account.format());
        }

        @Override
        public FileAnswer rewriteCustomer(Customer customer) {
            return online.rewrite(files.customers, customer.format());
        }

        @Override
        public void rollback() {
            online.rollback();
        }

        @Override
        public LocalDate today() {
            return online.now().toLocalDate();
        }

        @Override
        public DateVerdict checkDate(String date) {
            CobolRef<String> result = CobolRef.of(" ".repeat(80));
            dateCheck.getObject().handleCall(CobolRef.of(date), CobolRef.of("YYYYMMDD  "), result);
            return new DateVerdict(result.get().substring(0, 4), result.get().substring(15, 19));
        }

        @Override
        public void leave(Session session) {
            online.commit();
            online.transferPlainTo(session.toProgram, session);
        }

        @Override
        public void abend(String code, String message) {
            online.reportAbend(code, AccountUpdate.PROGRAM, message, "ERASE");
        }
    }

    // ---- entry points for callers that hold the COMMAREA as an object ----

    public Object handleTransaction(String transid, CoactupcCommarea request) {
        return entry.transaction(transid, request);
    }

    public Object handleTransaction(String transid, CoactupcCommarea request, byte[] area) {
        return entry.transaction(transid, request, area);
    }

    public CoactupcCommarea handleLink(CoactupcCommarea request) {
        return entry.link(request);
    }

    public CoactupcCommarea handleLink(CoactupcCommarea request, byte[] area) {
        return entry.link(request, area);
    }

    public byte[] lastAnswerBytes() {
        return entry.lastAnswerBytes();
    }

    public byte[] lastLinkBytes() {
        return entry.lastLinkBytes();
    }
}
