package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.account.AccountUpdate;
import com.gitgalaxy.modernized.account.UpdateScreen;
import com.gitgalaxy.modernized.batch.CobolFiles;
import com.gitgalaxy.modernized.batch.DatasetResolver;
import com.gitgalaxy.modernized.batch.MainframeClock;
import com.gitgalaxy.modernized.call.CobolRef;
import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Funcs;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.CommareaBinding;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.dto.contract.CarddemoCommarea;
import com.gitgalaxy.modernized.dto.contract.CoactupcCommarea;
import com.gitgalaxy.modernized.dto.contract.CoactupcWsThisProgcommarea;
import com.gitgalaxy.modernized.dto.screen.CactupaScreen;
import com.gitgalaxy.modernized.entity.vsam.AccountRecord;
import com.gitgalaxy.modernized.entity.vsam.CardXrefRecord;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.entity.vsam.CustomerRecord;
import com.gitgalaxy.modernized.repository.vsam.AccountRecordRepository;
import com.gitgalaxy.modernized.repository.vsam.CardXrefRecordRepository;
import com.gitgalaxy.modernized.repository.vsam.CustomerRecordRepository;

import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.time.LocalDateTime;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;
import java.util.Optional;
import java.util.function.BiConsumer;
import java.util.function.Function;
import java.util.function.Supplier;

import org.springframework.beans.factory.ObjectProvider;
import org.springframework.stereotype.Service;

/**
 * COACTUPC (transaction CAUP): the CICS side of the account update. The rules are in {@link AccountUpdate};
 * this class holds the COMMAREA layouts, the map and the three VSAM files.
 */
@Service
public class CoactupcService {

    private static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final byte BLANK = " ".getBytes(CS)[0];
    private static final int SESSION = 160;
    private static final int CONVERSATION = 873;
    private static final int COMMAREA = SESSION + CONVERSATION;
    private static final int RETURNED = 2000;
    private static final int AFTER = 437;

    /** The map's fields and their widths, in the order they are sent. */
    private static final String MAP_FIELDS = "TRNNAME:4 TITLE01:40 CURDATE:8 PGMNAME:8 TITLE02:40 CURTIME:8 ACCTSID:11 ACSTTUS:1 OPNYEAR:4 OPNMON:2 OPNDAY:2 ACRDLIM:15 "
            + "EXPYEAR:4 EXPMON:2 EXPDAY:2 ACSHLIM:15 RISYEAR:4 RISMON:2 RISDAY:2 ACURBAL:15 ACRCYCR:15 AADDGRP:10 ACRCYDB:15 ACSTNUM:9 "
            + "ACTSSN1:3 ACTSSN2:2 ACTSSN3:4 DOBYEAR:4 DOBMON:2 DOBDAY:2 ACSTFCO:3 ACSFNAM:25 ACSMNAM:25 ACSLNAM:25 ACSADL1:50 ACSSTTE:2 "
            + "ACSADL2:50 ACSZIPC:5 ACSCITY:50 ACSCTRY:3 ACSPH1A:3 ACSPH1B:3 ACSPH1C:4 ACSGOVT:20 ACSPH2A:3 ACSPH2B:3 ACSPH2C:4 "
            + "ACSEFTC:10 ACSPFLG:1 INFOMSG:45 ERRMSG:78 FKEYS:21 FKEY05:7 FKEY12:10";

    /** The map fields the BMS map right-justifies. */
    private static final String[] RIGHT_JUSTIFIED = {"OPNYEAR", "OPNMON", "OPNDAY", "EXPYEAR", "EXPMON",
        "EXPDAY", "RISYEAR", "RISMON", "RISDAY", "DOBYEAR", "DOBMON", "DOBDAY", "ACSPH1A", "ACSPH1B",
        "ACSPH1C", "ACSPH2A", "ACSPH2B", "ACSPH2C"};

    private final ObjectProvider<CsutldtcService> csutldtcService;
    private final AccountRecordRepository accounts;
    private final CardXrefRecordRepository cardXrefs;
    private final CustomerRecordRepository customers;

    public CoactupcService(ObjectProvider<CsutldtcService> csutldtcService,
            AccountRecordRepository accountRecordRepository, CardXrefRecordRepository cardXrefRecordRepository,
            CustomerRecordRepository customerRecordRepository, DatasetResolver datasets, CobolFiles files,
            MainframeClock clock) {
        this.csutldtcService = csutldtcService;
        this.accounts = accountRecordRepository;
        this.cardXrefs = cardXrefRecordRepository;
        this.customers = customerRecordRepository;
    }

    /** The program ends inside a command: an abend, or a task the region has ended. */
    private static final class TaskEnded extends RuntimeException {
        TaskEnded() {
            super(null, null, false, false);
        }
    }

    public void runTask(CicsTask task) {
        byte[] received = new byte[RETURNED];
        Arrays.fill(received, BLANK);
        Storage storage = new Storage(RETURNED);
        System.arraycopy(received, 0, storage.bytes, 0, RETURNED);
        CommareaBinding ca = CommareaBinding.of(task, storage, CS)
                .typed(CoactupcCommarea.class, COMMAREA, (dto, area) -> writeWhole(dto, area.bytes),
                        (dto, area) -> readWhole(dto, area.bytes))
                .typed(CarddemoCommarea.class, SESSION, (dto, area) -> writeSession(dto, area.bytes, 0),
                        (dto, area) -> readSession(dto, area.bytes, 0))
                .typed(CoactupcWsThisProgcommarea.class, CONVERSATION,
                        (dto, area) -> writeConversation(dto, area.bytes, 0),
                        (dto, area) -> readConversation(dto, area.bytes, 0))
                .bind();
        ca.run(() -> {
            try {
                turn(task, storage.bytes, ca.calen(), ca::toCaller);
            } catch (TaskEnded ended) {
                // XCTL or an abend ended the program
            }
        });
        if (!task.ended()) {
            ca.toCaller();
            task.returnTransid(null, null);
        }
    }

    private void turn(CicsTask task, byte[] passed, int length, Runnable toCaller) {
        task.handleAbend("ABEND-ROUTINE");
        Cics cics = new Cics(task, toCaller);
        AccountUpdate update = new AccountUpdate(cics);
        if (length > 0) {
            update.session = session(passed, 0);
            conversation(update, passed, SESSION);
        }
        if (update.turn(task.aid() == null ? "" : task.aid(), length == 0)) {
            byte[] left = new byte[RETURNED];
            Arrays.fill(left, BLANK);
            System.arraycopy(sessionBytes(update.session), 0, left, 0, SESSION);
            System.arraycopy(conversationBytes(update), 0, left, SESSION, CONVERSATION);
            CoactupcCommarea answer = new CoactupcCommarea();
            answer.setCarddemoCommarea(update.session);
            CoactupcWsThisProgcommarea state = new CoactupcWsThisProgcommarea();
            readConversation(state, left, SESSION);
            answer.setWsThisProgcommarea(state);
            toCaller.run();
            Storage returned = new Storage(RETURNED);
            System.arraycopy(left, 0, returned.bytes, 0, RETURNED);
            task.returnTransid("CAUP", DetCics.commareaOut(answer, Field.group(returned, 0, RETURNED), RETURNED, COMMAREA, CS),
                    RETURNED);
        }
    }

    // ---- CICS ----

    private final class Cics implements AccountUpdate.Region {
        private final CicsTask task;
        private final Runnable toCaller;

        Cics(CicsTask task, Runnable toCaller) {
            this.task = task;
            this.toCaller = toCaller;
        }

        @Override
        public Map<String, String> receive() {
            Map<String, String> typed = new HashMap<>();
            if (task.planned("RECEIVE-MAP", "CACTUPA")[0] == 0) {
                task.receive("CACTUPA", "COACTUP", CactupaScreen.class)
                        .ifPresent(screen -> typed.putAll(screen.screenValues()));
            }
            checkAbend();
            for (String field : RIGHT_JUSTIFIED) {
                typed.computeIfPresent(field, (name, value) -> rightJustified(value,
                        name.endsWith("YEAR") || name.endsWith("C") ? 4 : name.endsWith("A")
                                || name.endsWith("B") ? 3 : 2));
            }
            return typed;
        }

        @Override
        public void send(UpdateScreen screen) {
            CicsTask.MapSubfields subfields = new CicsTask.MapSubfields();
            Map<String, String> values = new HashMap<>();
            for (String field : MAP_FIELDS.split(" ")) {
                String name = field.substring(0, field.indexOf(':'));
                int width = Integer.parseInt(field.substring(name.length() + 1));
                String value = screen.values.get(name);
                values.put(name, value == null ? "\0".repeat(width) : pad(value, width));
                if (screen.cursor.contains(name)) {
                    subfields.cursor(name);
                }
                subfields.attr(name, screen.attributes.getOrDefault(name, 0));
                subfields.color(name, screen.colours.getOrDefault(name, 0));
                subfields.hilight(name, 0);
            }
            CactupaScreen map = CactupaScreen.fromValues(values);
            if (task.planned("SEND-MAP", "CACTUPA")[0] == 0) {
                task.sendMap("CACTUPA", "COACTUP", map, subfields, "ERASE", "FREEKB", "CURSOR");
            }
            checkAbend();
        }

        @Override
        public AccountUpdate.Read<AccountUpdate.XrefData> cardXref(String accountKey) {
            return read("CXACAIX", accountKey, false, () -> find(cardXrefStore(), accountKey), bytes -> {
                String record = text(bytes);
                return new AccountUpdate.XrefData(record.substring(16, 25), record.substring(0, 16));
            });
        }

        @Override
        public AccountUpdate.Read<AccountUpdate.AccountData> account(String accountKey, boolean forUpdate) {
            return read("ACCTDAT", accountKey, forUpdate, () -> find(accountStore(), accountKey),
                    CoactupcService::accountData);
        }

        @Override
        public AccountUpdate.Read<AccountUpdate.CustomerData> customer(String customerKey, boolean forUpdate) {
            return read("CUSTDAT", customerKey, forUpdate, () -> find(customerStore(), customerKey),
                    CoactupcService::customerData);
        }

        private <T> AccountUpdate.Read<T> read(String file, String key, boolean forUpdate,
                Supplier<Optional<byte[]>> find, Function<byte[], T> record) {
            CicsTask.FileRead<byte[]> read = forUpdate ? task.readForUpdate(file, find) : task.read(file, find);
            checkAbend();
            return new AccountUpdate.Read<>(read.resp(), read.resp2(),
                    read.record() == null ? null : record.apply(read.record()));
        }

        @Override
        public int rewriteAccount(AccountUpdate.Details changed) {
            int resp = task.rewrite("ACCTDAT", () -> accountStore().store(accountRecord(changed)));
            checkAbend();
            return resp;
        }

        @Override
        public int rewriteCustomer(AccountUpdate.Details changed) {
            int resp = task.rewrite("CUSTDAT", () -> customerStore().store(customerRecord(changed)));
            checkAbend();
            return resp;
        }

        private DetCics.Store<AccountRecord> accountStore() {
            if (CicsTask.undefinableFile("ACCTDAT") || task.undefinedInRegion("ACCTDAT")) {
                return DetCics.Store.undefined(CS);
            }
            return new DetCics.Store<AccountRecord>(accounts::findAll, e -> e.toRecord(CS),
                    b -> AccountRecord.fromRecord(b, CS), e -> task.write("ACCTDAT", () -> accounts.save(e)),
                    e -> task.write("ACCTDAT", () -> accounts.delete(e)), 0, 11, CS)
                    .withFindById(key -> accounts.findById(Long.parseLong(text(key).substring(0, 11))))
                    .withLengths(CicsTask.recordLengths("AccountRecord"));
        }

        private DetCics.Store<CardXrefRecord> cardXrefStore() {
            if (CicsTask.undefinableFile("CXACAIX") || task.undefinedInRegion("CXACAIX")) {
                return DetCics.Store.undefined(CS);
            }
            return new DetCics.Store<CardXrefRecord>(cardXrefs::findAll, e -> e.toRecord(CS),
                    b -> CardXrefRecord.fromRecord(b, CS), e -> task.write("CXACAIX", () -> cardXrefs.save(e)),
                    e -> task.write("CXACAIX", () -> cardXrefs.delete(e)), 25, 11, CS)
                    .withLengths(CicsTask.recordLengths("CardXrefRecord"));
        }

        private DetCics.Store<CustomerRecord> customerStore() {
            if (CicsTask.undefinableFile("CUSTDAT") || task.undefinedInRegion("CUSTDAT")) {
                return DetCics.Store.undefined(CS);
            }
            return new DetCics.Store<CustomerRecord>(customers::findAll, e -> e.toRecord(CS),
                    b -> CustomerRecord.fromRecord(b, CS), e -> task.write("CUSTDAT", () -> customers.save(e)),
                    e -> task.write("CUSTDAT", () -> customers.delete(e)), 0, 9, CS)
                    .withFindById(key -> customers.findById(Integer.parseInt(text(key).substring(0, 9))))
                    .withLengths(CicsTask.recordLengths("CustomerRecord"));
        }

        private Optional<byte[]> find(DetCics.Store<?> store, String key) {
            return store.find(key.getBytes(CS));
        }

        @Override
        public void rollback() {
            if (task.planned("ROLLBACK", "-")[0] == 0) {
                task.rollback();
            }
            checkAbend();
        }

        @Override
        public void syncpoint() {
            if (task.planned("SYNCPOINT", "-")[0] == 0) {
                task.syncpoint();
            }
            checkAbend();
        }

        @Override
        public void transfer(CarddemoCommarea session) {
            String response = task.xctl(session.getCdemoToProgram().strip(), session, (Integer) null,
                    sessionBytes(session));
            if (!"NORMAL".equals(response)) {
                // A transfer that failed is an unhandled condition: the abend it raises reaches HANDLE ABEND.
                if (task.abendOnCondition(DetCics.condition(DetCics.resp(response))) != null) {
                    abend("", "COACTUPC", "", "");
                }
                ended();
            }
        }

        @Override
        public BigDecimal amount(String typed) {
            return Funcs.testNumvalC(typed).signum() == 0 ? Funcs.numvalC(typed) : null;
        }

        @Override
        public BigDecimal number(String typed) {
            return Funcs.testNumval(typed).signum() == 0 ? Funcs.numval(typed) : null;
        }

        @Override
        public AccountUpdate.DateCheck checkDate(String yyyymmdd) {
            CobolRef<String> result = CobolRef.of(" ".repeat(80));
            csutldtcService.getObject().handleCall(CobolRef.of(yyyymmdd), CobolRef.of("YYYYMMDD  "), result);
            String answer = result.get();
            return new AccountUpdate.DateCheck(answer.substring(0, 4), answer.substring(15, 19));
        }

        @Override
        public LocalDateTime now() {
            return task.now();
        }

        @Override
        public void abend(String code, String culprit, String reason, String message) {
            String data = pad(code, 4) + pad(culprit, 8) + pad(reason, 50) + pad(message, 72);
            if (task.planned("SEND-TEXT", "-")[0] == 0) {
                task.sendText(data, data.length(), "ERASE");
            }
            task.handleAbendCancel();
            task.abend("9999");
            ended();
        }

        // Source defect, kept: the routine's default message tests for low-values, but the field holds
        // spaces, so an unexpected abend is reported without one.
        /** A command that abended runs the HANDLE ABEND routine; one that ended the task ends the program. */
        private void checkAbend() {
            if (task.abendExit() != null) {
                abend("", "COACTUPC", "", "");
            }
            if (task.ended()) {
                ended();
            }
        }

        private void ended() {
            if (task.level() > 1) {
                toCaller.run();
            }
            throw new TaskEnded();
        }
    }

    private static String rightJustified(String value, int width) {
        String text = value.stripTrailing();
        return text.length() >= width ? text.substring(text.length() - width)
                : " ".repeat(width - text.length()) + text;
    }

    // ---- records ----

    private static AccountUpdate.AccountData accountData(byte[] bytes) {
        Fields f = new Fields(text(bytes));
        return new AccountUpdate.AccountData(f.next(11), f.next(1), f.next(12), f.next(12), f.next(12),
                f.next(10), f.next(10), f.next(10), f.next(12), f.next(12), f.skip(10).next(10));
    }

    private static AccountUpdate.CustomerData customerData(byte[] bytes) {
        Fields f = new Fields(text(bytes));
        return new AccountUpdate.CustomerData(f.next(9), f.next(25), f.next(25), f.next(25), f.next(50),
                f.next(50), f.next(50), f.next(2), f.next(3), f.next(10), f.next(15), f.next(15), f.next(9),
                f.next(20), f.next(10), f.next(10), f.next(1), f.next(3));
    }

    /** ACCT-UPDATE-RECORD: its group id lands where ACCOUNT-RECORD keeps the zip (kept from the source). */
    private static byte[] accountRecord(AccountUpdate.Details d) {
        String record = d.acctId + d.status + money(d.currBal) + money(d.creditLimit) + money(d.cashLimit)
                + dashed(d.openDate) + dashed(d.expiryDate) + dashed(d.reissueDate) + money(d.cycCredit)
                + money(d.cycDebit) + d.groupId;
        return pad(record, 300).getBytes(CS);
    }

    private static byte[] customerRecord(AccountUpdate.Details d) {
        String record = digits(d.custId, 9) + d.first + d.middle + d.last + d.address1 + d.address2 + d.city
                + d.state + d.country + d.zip + pad(phone(d.phone1), 15) + pad(phone(d.phone2), 15)
                + digits(d.ssn, 9) + d.govtId + dashed(d.dob) + d.eftId + d.priHolder + digits(d.fico, 3);
        return pad(record, 500).getBytes(CS);
    }

    /** A numeric move of a text: the digit of each place, zero where there is none. */
    private static String digits(String value, int width) {
        StringBuilder out = new StringBuilder();
        for (char c : pad(value, width).toCharArray()) {
            out.append(c >= '0' && c <= '9' ? c : '0');
        }
        return out.toString();
    }

    private static String money(String stored) {
        return stored.isBlank() ? "00000000000{" : stored;
    }

    private static String dashed(String yyyymmdd) {
        return yyyymmdd.substring(0, 4) + "-" + yyyymmdd.substring(4, 6) + "-" + yyyymmdd.substring(6, 8);
    }

    private static String phone(String stored) {
        return "(" + stored.substring(1, 4) + ")" + stored.substring(5, 8) + "-" + stored.substring(9, 13);
    }

    /** Consecutive fixed-width fields of a record. */
    private static final class Fields {
        private final String text;
        private int at;

        Fields(String text) {
            this.text = text;
        }

        String next(int width) {
            String value = text.substring(at, at + width);
            at += width;
            return value;
        }

        Fields skip(int width) {
            at += width;
            return this;
        }
    }

    private static String text(byte[] bytes) {
        return new String(bytes, CS);
    }

    private static String pad(String value, int width) {
        String text = value == null ? "" : value;
        return text.length() >= width ? text.substring(0, width) : text + " ".repeat(width - text.length());
    }

    // ---- COMMAREA layouts ----

    /** One elementary item: its width and the DTO property that holds it. */
    private record Item<D>(int width, Function<D, String> get, BiConsumer<D, String> set) { }

    private static <D> Item<D> item(int width, Function<D, String> get, BiConsumer<D, String> set) {
        return new Item<>(width, get, set);
    }

    private static <D> Item<D> number(int width, Function<D, Number> get, BiConsumer<D, Long> set) {
        return new Item<>(width, dto -> {
            Number value = get.apply(dto);
            String digits = Long.toString(value == null ? 0 : Math.abs(value.longValue()));
            String padded = "0".repeat(Math.max(0, width - digits.length())) + digits;
            return padded.substring(padded.length() - width);
        }, (dto, value) -> {
            String digits = value.replaceAll("[^0-9]", "");
            set.accept(dto, digits.isEmpty() ? 0L : Long.parseLong(digits));
        });
    }

    private static <D> void read(java.util.List<Item<D>> layout, D dto, byte[] area, int at) {
        for (Item<D> item : layout) {
            item.set().accept(dto, new String(area, at, item.width(), CS));
            at += item.width();
        }
    }

    private static <D> void write(java.util.List<Item<D>> layout, D dto, byte[] area, int at) {
        for (Item<D> item : layout) {
            System.arraycopy(pad(item.get().apply(dto), item.width()).getBytes(CS), 0, area, at, item.width());
            at += item.width();
        }
    }

    private static final java.util.List<Item<CarddemoCommarea>> SESSION_LAYOUT = java.util.List.of(
            item(4, CarddemoCommarea::getCdemoFromTranid, CarddemoCommarea::setCdemoFromTranid),
            item(8, CarddemoCommarea::getCdemoFromProgram, CarddemoCommarea::setCdemoFromProgram),
            item(4, CarddemoCommarea::getCdemoToTranid, CarddemoCommarea::setCdemoToTranid),
            item(8, CarddemoCommarea::getCdemoToProgram, CarddemoCommarea::setCdemoToProgram),
            item(8, CarddemoCommarea::getCdemoUserId, CarddemoCommarea::setCdemoUserId),
            item(1, CarddemoCommarea::getCdemoUserType, CarddemoCommarea::setCdemoUserType),
            number(1, CarddemoCommarea::getCdemoPgmContext, (dto, value) -> dto.setCdemoPgmContext(value.intValue())),
            number(9, CarddemoCommarea::getCdemoCustId, (dto, value) -> dto.setCdemoCustId(value.intValue())),
            item(25, CarddemoCommarea::getCdemoCustFname, CarddemoCommarea::setCdemoCustFname),
            item(25, CarddemoCommarea::getCdemoCustMname, CarddemoCommarea::setCdemoCustMname),
            item(25, CarddemoCommarea::getCdemoCustLname, CarddemoCommarea::setCdemoCustLname),
            number(11, CarddemoCommarea::getCdemoAcctId, CarddemoCommarea::setCdemoAcctId),
            item(1, CarddemoCommarea::getCdemoAcctStatus, CarddemoCommarea::setCdemoAcctStatus),
            number(16, CarddemoCommarea::getCdemoCardNum, CarddemoCommarea::setCdemoCardNum),
            item(7, CarddemoCommarea::getCdemoLastMap, CarddemoCommarea::setCdemoLastMap),
            item(7, CarddemoCommarea::getCdemoLastMapset, CarddemoCommarea::setCdemoLastMapset));

    private static final java.util.List<Item<CoactupcWsThisProgcommarea>> CONVERSATION_LAYOUT = java.util.List.of(
            item(1, CoactupcWsThisProgcommarea::getAcupChangeAction, CoactupcWsThisProgcommarea::setAcupChangeAction),
            item(11, CoactupcWsThisProgcommarea::getAcupOldAcctIdX, CoactupcWsThisProgcommarea::setAcupOldAcctIdX),
            item(1, CoactupcWsThisProgcommarea::getAcupOldActiveStatus, CoactupcWsThisProgcommarea::setAcupOldActiveStatus),
            item(12, CoactupcWsThisProgcommarea::getAcupOldCurrBal, CoactupcWsThisProgcommarea::setAcupOldCurrBal),
            item(12, CoactupcWsThisProgcommarea::getAcupOldCreditLimit, CoactupcWsThisProgcommarea::setAcupOldCreditLimit),
            item(12, CoactupcWsThisProgcommarea::getAcupOldCashCreditLimit, CoactupcWsThisProgcommarea::setAcupOldCashCreditLimit),
            item(8, CoactupcWsThisProgcommarea::getAcupOldOpenDate, CoactupcWsThisProgcommarea::setAcupOldOpenDate),
            item(8, CoactupcWsThisProgcommarea::getAcupOldExpiraionDate, CoactupcWsThisProgcommarea::setAcupOldExpiraionDate),
            item(8, CoactupcWsThisProgcommarea::getAcupOldReissueDate, CoactupcWsThisProgcommarea::setAcupOldReissueDate),
            item(12, CoactupcWsThisProgcommarea::getAcupOldCurrCycCredit, CoactupcWsThisProgcommarea::setAcupOldCurrCycCredit),
            item(12, CoactupcWsThisProgcommarea::getAcupOldCurrCycDebit, CoactupcWsThisProgcommarea::setAcupOldCurrCycDebit),
            item(10, CoactupcWsThisProgcommarea::getAcupOldGroupId, CoactupcWsThisProgcommarea::setAcupOldGroupId),
            item(9, CoactupcWsThisProgcommarea::getAcupOldCustIdX, CoactupcWsThisProgcommarea::setAcupOldCustIdX),
            item(25, CoactupcWsThisProgcommarea::getAcupOldCustFirstName, CoactupcWsThisProgcommarea::setAcupOldCustFirstName),
            item(25, CoactupcWsThisProgcommarea::getAcupOldCustMiddleName, CoactupcWsThisProgcommarea::setAcupOldCustMiddleName),
            item(25, CoactupcWsThisProgcommarea::getAcupOldCustLastName, CoactupcWsThisProgcommarea::setAcupOldCustLastName),
            item(50, CoactupcWsThisProgcommarea::getAcupOldCustAddrLine1, CoactupcWsThisProgcommarea::setAcupOldCustAddrLine1),
            item(50, CoactupcWsThisProgcommarea::getAcupOldCustAddrLine2, CoactupcWsThisProgcommarea::setAcupOldCustAddrLine2),
            item(50, CoactupcWsThisProgcommarea::getAcupOldCustAddrLine3, CoactupcWsThisProgcommarea::setAcupOldCustAddrLine3),
            item(2, CoactupcWsThisProgcommarea::getAcupOldCustAddrStateCd, CoactupcWsThisProgcommarea::setAcupOldCustAddrStateCd),
            item(3, CoactupcWsThisProgcommarea::getAcupOldCustAddrCountryCd, CoactupcWsThisProgcommarea::setAcupOldCustAddrCountryCd),
            item(10, CoactupcWsThisProgcommarea::getAcupOldCustAddrZip, CoactupcWsThisProgcommarea::setAcupOldCustAddrZip),
            item(15, CoactupcWsThisProgcommarea::getAcupOldCustPhoneNum1, CoactupcWsThisProgcommarea::setAcupOldCustPhoneNum1),
            item(15, CoactupcWsThisProgcommarea::getAcupOldCustPhoneNum2, CoactupcWsThisProgcommarea::setAcupOldCustPhoneNum2),
            item(9, CoactupcWsThisProgcommarea::getAcupOldCustSsnX, CoactupcWsThisProgcommarea::setAcupOldCustSsnX),
            item(20, CoactupcWsThisProgcommarea::getAcupOldCustGovtIssuedId, CoactupcWsThisProgcommarea::setAcupOldCustGovtIssuedId),
            item(8, CoactupcWsThisProgcommarea::getAcupOldCustDobYyyyMmDd, CoactupcWsThisProgcommarea::setAcupOldCustDobYyyyMmDd),
            item(10, CoactupcWsThisProgcommarea::getAcupOldCustEftAccountId, CoactupcWsThisProgcommarea::setAcupOldCustEftAccountId),
            item(1, CoactupcWsThisProgcommarea::getAcupOldCustPriHolderInd, CoactupcWsThisProgcommarea::setAcupOldCustPriHolderInd),
            item(3, CoactupcWsThisProgcommarea::getAcupOldCustFicoScoreX, CoactupcWsThisProgcommarea::setAcupOldCustFicoScoreX),
            item(11, CoactupcWsThisProgcommarea::getAcupNewAcctIdX, CoactupcWsThisProgcommarea::setAcupNewAcctIdX),
            item(1, CoactupcWsThisProgcommarea::getAcupNewActiveStatus, CoactupcWsThisProgcommarea::setAcupNewActiveStatus),
            item(12, CoactupcWsThisProgcommarea::getAcupNewCurrBal, CoactupcWsThisProgcommarea::setAcupNewCurrBal),
            item(12, CoactupcWsThisProgcommarea::getAcupNewCreditLimit, CoactupcWsThisProgcommarea::setAcupNewCreditLimit),
            item(12, CoactupcWsThisProgcommarea::getAcupNewCashCreditLimit, CoactupcWsThisProgcommarea::setAcupNewCashCreditLimit),
            item(8, CoactupcWsThisProgcommarea::getAcupNewOpenDate, CoactupcWsThisProgcommarea::setAcupNewOpenDate),
            item(8, CoactupcWsThisProgcommarea::getAcupNewExpiraionDate, CoactupcWsThisProgcommarea::setAcupNewExpiraionDate),
            item(8, CoactupcWsThisProgcommarea::getAcupNewReissueDate, CoactupcWsThisProgcommarea::setAcupNewReissueDate),
            item(12, CoactupcWsThisProgcommarea::getAcupNewCurrCycCredit, CoactupcWsThisProgcommarea::setAcupNewCurrCycCredit),
            item(12, CoactupcWsThisProgcommarea::getAcupNewCurrCycDebit, CoactupcWsThisProgcommarea::setAcupNewCurrCycDebit),
            item(10, CoactupcWsThisProgcommarea::getAcupNewGroupId, CoactupcWsThisProgcommarea::setAcupNewGroupId),
            item(9, CoactupcWsThisProgcommarea::getAcupNewCustIdX, CoactupcWsThisProgcommarea::setAcupNewCustIdX),
            item(25, CoactupcWsThisProgcommarea::getAcupNewCustFirstName, CoactupcWsThisProgcommarea::setAcupNewCustFirstName),
            item(25, CoactupcWsThisProgcommarea::getAcupNewCustMiddleName, CoactupcWsThisProgcommarea::setAcupNewCustMiddleName),
            item(25, CoactupcWsThisProgcommarea::getAcupNewCustLastName, CoactupcWsThisProgcommarea::setAcupNewCustLastName),
            item(50, CoactupcWsThisProgcommarea::getAcupNewCustAddrLine1, CoactupcWsThisProgcommarea::setAcupNewCustAddrLine1),
            item(50, CoactupcWsThisProgcommarea::getAcupNewCustAddrLine2, CoactupcWsThisProgcommarea::setAcupNewCustAddrLine2),
            item(50, CoactupcWsThisProgcommarea::getAcupNewCustAddrLine3, CoactupcWsThisProgcommarea::setAcupNewCustAddrLine3),
            item(2, CoactupcWsThisProgcommarea::getAcupNewCustAddrStateCd, CoactupcWsThisProgcommarea::setAcupNewCustAddrStateCd),
            item(3, CoactupcWsThisProgcommarea::getAcupNewCustAddrCountryCd, CoactupcWsThisProgcommarea::setAcupNewCustAddrCountryCd),
            item(10, CoactupcWsThisProgcommarea::getAcupNewCustAddrZip, CoactupcWsThisProgcommarea::setAcupNewCustAddrZip),
            item(15, CoactupcWsThisProgcommarea::getAcupNewCustPhoneNum1, CoactupcWsThisProgcommarea::setAcupNewCustPhoneNum1),
            item(15, CoactupcWsThisProgcommarea::getAcupNewCustPhoneNum2, CoactupcWsThisProgcommarea::setAcupNewCustPhoneNum2),
            item(3, CoactupcWsThisProgcommarea::getAcupNewCustSsn1, CoactupcWsThisProgcommarea::setAcupNewCustSsn1),
            item(2, CoactupcWsThisProgcommarea::getAcupNewCustSsn2, CoactupcWsThisProgcommarea::setAcupNewCustSsn2),
            item(4, CoactupcWsThisProgcommarea::getAcupNewCustSsn3, CoactupcWsThisProgcommarea::setAcupNewCustSsn3),
            item(20, CoactupcWsThisProgcommarea::getAcupNewCustGovtIssuedId, CoactupcWsThisProgcommarea::setAcupNewCustGovtIssuedId),
            item(8, CoactupcWsThisProgcommarea::getAcupNewCustDobYyyyMmDd, CoactupcWsThisProgcommarea::setAcupNewCustDobYyyyMmDd),
            item(10, CoactupcWsThisProgcommarea::getAcupNewCustEftAccountId, CoactupcWsThisProgcommarea::setAcupNewCustEftAccountId),
            item(1, CoactupcWsThisProgcommarea::getAcupNewCustPriHolderInd, CoactupcWsThisProgcommarea::setAcupNewCustPriHolderInd),
            item(3, CoactupcWsThisProgcommarea::getAcupNewCustFicoScoreX, CoactupcWsThisProgcommarea::setAcupNewCustFicoScoreX));

    private void readSession(CarddemoCommarea dto, byte[] area, int at) {
        read(SESSION_LAYOUT, dto, area, at);
    }

    private void writeSession(CarddemoCommarea dto, byte[] area, int at) {
        write(SESSION_LAYOUT, dto, area, at);
    }

    private void readConversation(CoactupcWsThisProgcommarea dto, byte[] area, int at) {
        read(CONVERSATION_LAYOUT, dto, area, at);
    }

    private void writeConversation(CoactupcWsThisProgcommarea dto, byte[] area, int at) {
        write(CONVERSATION_LAYOUT, dto, area, at);
    }

    private void readWhole(CoactupcCommarea dto, byte[] area) {
        if (dto.getCarddemoCommarea() == null) {
            dto.setCarddemoCommarea(new CarddemoCommarea());
        }
        if (dto.getWsThisProgcommarea() == null) {
            dto.setWsThisProgcommarea(new CoactupcWsThisProgcommarea());
        }
        readSession(dto.getCarddemoCommarea(), area, 0);
        readConversation(dto.getWsThisProgcommarea(), area, SESSION);
    }

    private void writeWhole(CoactupcCommarea dto, byte[] area) {
        if (dto.getCarddemoCommarea() != null) {
            writeSession(dto.getCarddemoCommarea(), area, 0);
        }
        if (dto.getWsThisProgcommarea() != null) {
            writeConversation(dto.getWsThisProgcommarea(), area, SESSION);
        }
    }

    private CarddemoCommarea session(byte[] area, int at) {
        CarddemoCommarea session = new CarddemoCommarea();
        readSession(session, area, at);
        return session;
    }

    private byte[] sessionBytes(CarddemoCommarea session) {
        byte[] bytes = new byte[SESSION];
        writeSession(session, bytes, 0);
        return bytes;
    }

    /** The conversation area: the state byte, then the fetched values and the typed values, laid out alike. */
    private static void conversation(AccountUpdate update, byte[] area, int at) {
        update.action = new String(area, at, 1, CS).charAt(0);
        details(update.before, new Fields(new String(area, at + 1, AFTER - 1, CS)));
        details(update.after, new Fields(new String(area, at + AFTER, AFTER - 1, CS)));
    }

    private static void details(AccountUpdate.Details d, Fields f) {
        d.acctId = f.next(11);
        d.status = f.next(1);
        d.currBal = f.next(12);
        d.creditLimit = f.next(12);
        d.cashLimit = f.next(12);
        d.openDate = f.next(8);
        d.expiryDate = f.next(8);
        d.reissueDate = f.next(8);
        d.cycCredit = f.next(12);
        d.cycDebit = f.next(12);
        d.groupId = f.next(10);
        d.custId = f.next(9);
        d.first = f.next(25);
        d.middle = f.next(25);
        d.last = f.next(25);
        d.address1 = f.next(50);
        d.address2 = f.next(50);
        d.city = f.next(50);
        d.state = f.next(2);
        d.country = f.next(3);
        d.zip = f.next(10);
        d.phone1 = f.next(15);
        d.phone2 = f.next(15);
        d.ssn = f.next(9);
        d.govtId = f.next(20);
        d.dob = f.next(8);
        d.eftId = f.next(10);
        d.priHolder = f.next(1);
        d.fico = f.next(3);
    }

    private static String details(AccountUpdate.Details d) {
        return d.acctId + d.status + d.currBal + d.creditLimit + d.cashLimit + d.openDate + d.expiryDate
                + d.reissueDate + d.cycCredit + d.cycDebit + d.groupId + d.custId + d.first + d.middle + d.last
                + d.address1 + d.address2 + d.city + d.state + d.country + d.zip + d.phone1 + d.phone2 + d.ssn
                + d.govtId + d.dob + d.eftId + d.priHolder + d.fico;
    }

    private static byte[] conversationBytes(AccountUpdate update) {
        return (update.action + details(update.before) + details(update.after)).getBytes(CS);
    }

    public Object handleTransaction(String transid, CoactupcCommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.transaction(transid, request);
        region.run(task, "COACTUPC", this::runTask);
        Object answer = task.returned(Object.class);
        if (answer instanceof byte[] wide) {
            Object read = wideAnswer(wide, CoactupcCommarea.class);
            return read != null ? read : answer;
        }
        return answer;
    }

    public Object handleTransaction(String transid, CoactupcCommarea request, byte[] area) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.transaction(transid, request, area);
        region.run(task, "COACTUPC", this::runTask);
        lastAnswerBytes = task.returnedBytes();
        Object answer = task.returned(Object.class);
        if (answer instanceof byte[] wide) {
            Object read = wideAnswer(wide, CoactupcCommarea.class);
            return read != null ? read : answer;
        }
        return answer;
    }

    public CoactupcCommarea handleLink(CoactupcCommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked("COACTUPC", request);
        region.run(task, "COACTUPC", this::runTask);
        return request;
    }

    public CoactupcCommarea handleLink(CoactupcCommarea request, byte[] area) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked("COACTUPC", request, area);
        region.run(task, "COACTUPC", this::runTask);
        byte[] left = task.linkAreaView();
        lastLinkBytes = task.linkAreaTaken() && left != null ? java.util.Arrays.copyOf(left, left.length) : null;
        return request;
    }

    // @facade-helper: a handleTransaction answer read from the COMMAREA bytes a RETURN passed (#4695)
    /** #4695: the COMMAREA bytes a RETURN passed with a LENGTH past the DTO (the region's EBCDIC), read through
     *  `type`'s layout (fromCommarea, #4449) in this port's page; null when `type` has no layout or the bytes are
     *  shorter than its record. @facade-helper */
    private static <T> T wideAnswer(byte[] ebcdic, Class<T> type) {
        try {
            return type.cast(type.getMethod("fromCommarea", byte[].class).invoke(null, (Object) DetCics.commareaIn(ebcdic, CS)));
        } catch (ReflectiveOperationException e) {
            return null;
        }
    }

    // @facade-helper: the bytes the last byte-carrying handleTransaction answered
    private byte[] lastAnswerBytes;

    /** The bytes the last byte-carrying handleTransaction's RETURN passed on (a copy; null: none).
     *  @facade-helper */
    public byte[] lastAnswerBytes() { return DetCics.copyBytes(lastAnswerBytes); }

    // @facade-helper: the bytes the last byte-carrying handleLink's program left in the COMMAREA
    private byte[] lastLinkBytes;

    /** The bytes the last byte-carrying handleLink's program left in the LINK COMMAREA (a copy; null: it
     *  took none -- its DTO is the COMMAREA). @facade-helper */
    public byte[] lastLinkBytes() { return DetCics.copyBytes(lastLinkBytes); }
}
