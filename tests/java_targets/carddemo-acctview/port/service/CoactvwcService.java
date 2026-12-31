package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.accountview.AccountView;
import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.CoactvwcCommarea;
import com.gitgalaxy.modernized.dto.screen.CactvwaScreen;
import com.gitgalaxy.modernized.online.Account;
import com.gitgalaxy.modernized.online.CardDemoFiles;
import com.gitgalaxy.modernized.online.Customer;
import com.gitgalaxy.modernized.online.Decimal;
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

import org.springframework.stereotype.Service;

/** COACTVWC (transaction CAVW): the CICS side of the account view. The rules are in {@link AccountView}. */
@Service
public class CoactvwcService {

    private static final SessionLayout<CoactvwcCommarea> SESSION = SessionLayout.nested(CoactvwcCommarea.class,
            CoactvwcCommarea::new, "carddemoCommarea", "wsThisProgcommarea.caFromProgram:8",
            "wsThisProgcommarea.caFromTranid:4");
    private static final int RETURNED = 2000;
    private static final ScreenMap MAP = new ScreenMap(CactvwaScreen.MAP, CactvwaScreen.MAPSET, CactvwaScreen.LAYOUT,
            CactvwaScreen.class, CactvwaScreen::fromValues);

    private final CardDemoFiles files;
    private final Entry entry = new Entry(AccountView.PROGRAM, this::runTask);

    public CoactvwcService(CardDemoFiles files) {
        this.files = files;
    }

    public void runTask(CicsTask task) {
        OnlineTask.run(task, SESSION, online -> {
            online.onAbend(() -> online.reportAbend("", AccountView.PROGRAM, ""));
            Session session = online.isFirst() ? new Session() : online.session();
            new AccountView(new AccountViewTerminal(online), session).turn(online.foldedKey());
            online.returnTo(AccountView.TRANSACTION, session, RETURNED);
        }, SessionLayout.PLAIN);
    }

    private final class AccountViewTerminal implements AccountView.Terminal {
        private final OnlineTask online;
        private final Screen screen = new Screen();

        AccountViewTerminal(OnlineTask online) {
            this.online = online;
        }

        @Override
        public String receive() {
            MAP.receive(online, screen);
            return screen.get("ACCTSID", 11);
        }

        @Override
        public void show(AccountView.Page page) {
            screen.clear();
            screen.header(AccountView.TRANSACTION, AccountView.PROGRAM, online.now());
            accountId(page);
            if (page.account() != null) {
                account(page.account());
            }
            if (page.customer() != null) {
                customer(page.customer());
            }
            screen.set("INFOMSG", "Enter or update id of account to display");
            screen.colour("INFOMSG", Screen.NEUTRAL);
            screen.set("ERRMSG", Text.fit(page.message(), Messages.WIDTH));
            MAP.trySend(online, screen, "ERASE", "FREEKB", "CURSOR");
        }

        /** A wrong number is red; a missing one is marked with a star, once the user has searched. */
        private void accountId(AccountView.Page page) {
            boolean missing = page.accountCheck() == FieldCheck.BLANK && page.searched();
            if (missing) {
                screen.set("ACCTSID", "*");
            } else if (page.accountCheck() != FieldCheck.BLANK) {
                screen.set("ACCTSID", page.accountId());
            }
            screen.attribute("ACCTSID", Screen.EDITABLE);
            screen.cursorAt("ACCTSID");
            if (missing || page.accountCheck() == FieldCheck.WRONG) {
                screen.colour("ACCTSID", Screen.RED);
            }
        }

        private void account(Account account) {
            screen.set("ACSTTUS", account.activeStatus());
            screen.set("ACURBAL", Decimal.grouped(account.balance()));
            screen.set("ACRDLIM", Decimal.grouped(account.creditLimit()));
            screen.set("ACSHLIM", Decimal.grouped(account.cashCreditLimit()));
            screen.set("ACRCYCR", Decimal.grouped(account.cycleCredit()));
            screen.set("ACRCYDB", Decimal.grouped(account.cycleDebit()));
            screen.set("ADTOPEN", account.openDate());
            screen.set("AEXPDT", account.expiryDate());
            screen.set("AREISDT", account.reissueDate());
            screen.set("AADDGRP", account.group());
        }

        private void customer(Customer customer) {
            screen.set("ACSTNUM", customer.id());
            screen.set("ACSTSSN", dashed(customer.socialSecurityNumber()));
            screen.set("ACSTFCO", customer.creditScore());
            screen.set("ACSTDOB", customer.birthDate());
            screen.set("ACSFNAM", customer.firstName());
            screen.set("ACSMNAM", customer.middleName());
            screen.set("ACSLNAM", customer.lastName());
            screen.set("ACSADL1", customer.addressLine1());
            screen.set("ACSADL2", customer.addressLine2());
            screen.set("ACSCITY", customer.city());
            screen.set("ACSSTTE", customer.state());
            screen.set("ACSZIPC", customer.zip());
            screen.set("ACSCTRY", customer.country());
            screen.set("ACSPHN1", customer.phone1());
            screen.set("ACSPHN2", customer.phone2());
            screen.set("ACSGOVT", customer.governmentId());
            screen.set("ACSEFTC", customer.transferAccountId());
            screen.set("ACSPFLG", customer.primaryCardHolder());
        }

        /** {@code 123-45-6789}; the field's twelfth position is not sent. */
        private String dashed(String number) {
            return number.substring(0, 3) + "-" + number.substring(3, 5) + "-" + number.substring(5) + "\0";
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
        public void leave(Session session) {
            online.transferPlainTo(session.toProgram, session);
        }

        @Override
        public void giveUp(String message) {
            online.giveUp(AccountView.PROGRAM, message);
        }
    }

    // ---- entry points for callers that hold the COMMAREA as an object ----

    public Object handleTransaction(String transid, CoactvwcCommarea request) {
        return entry.transaction(transid, request);
    }

    public Object handleTransaction(String transid, CoactvwcCommarea request, byte[] area) {
        return entry.transaction(transid, request, area);
    }

    public CoactvwcCommarea handleLink(CoactvwcCommarea request) {
        return entry.link(request);
    }

    public CoactvwcCommarea handleLink(CoactvwcCommarea request, byte[] area) {
        return entry.link(request, area);
    }

    public byte[] lastAnswerBytes() {
        return entry.lastAnswerBytes();
    }

    public byte[] lastLinkBytes() {
        return entry.lastLinkBytes();
    }
}
