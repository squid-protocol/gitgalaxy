package com.gitgalaxy.modernized.online;

import com.gitgalaxy.modernized.entity.vsam.AccountRecord;
import com.gitgalaxy.modernized.entity.vsam.CardRecord;
import com.gitgalaxy.modernized.entity.vsam.CardXrefRecord;
import com.gitgalaxy.modernized.entity.vsam.CustomerRecord;
import com.gitgalaxy.modernized.entity.vsam.SecUserData;
import com.gitgalaxy.modernized.entity.vsam.TranRecord;
import com.gitgalaxy.modernized.repository.vsam.AccountRecordRepository;
import com.gitgalaxy.modernized.repository.vsam.CardRecordRepository;
import com.gitgalaxy.modernized.repository.vsam.CardXrefRecordRepository;
import com.gitgalaxy.modernized.repository.vsam.CustomerRecordRepository;
import com.gitgalaxy.modernized.repository.vsam.SecUserDataRepository;
import com.gitgalaxy.modernized.repository.vsam.TranRecordRepository;

import java.nio.charset.Charset;

import org.springframework.stereotype.Component;

/** The files CardDemo's screens use, under the names CICS knows them by. */
@Component
public class CardDemoFiles {

    private static final Charset CS = OnlineTask.CHARSET;

    public final CardDemoFile<SecUserData> users;
    public final CardDemoFile<AccountRecord> accounts;
    public final CardDemoFile<CustomerRecord> customers;
    public final CardDemoFile<CardRecord> cards;
    public final CardDemoFile<CardRecord> cardsByAccount;
    public final CardDemoFile<CardXrefRecord> crossReferences;
    public final CardDemoFile<CardXrefRecord> crossReferencesByAccount;
    public final CardDemoFile<TranRecord> transactions;

    public CardDemoFiles(SecUserDataRepository user, AccountRecordRepository account, CustomerRecordRepository customer,
            CardRecordRepository card, CardXrefRecordRepository crossReference, TranRecordRepository transaction) {
        users = new CardDemoFile<>("USRSEC", "SecUserData", user, e -> e.toRecord(CS),
                b -> SecUserData.fromRecord(b, CS), key -> user.findById(text(key, 8)), 0, 8);
        accounts = new CardDemoFile<>("ACCTDAT", "AccountRecord", account, e -> e.toRecord(CS),
                b -> AccountRecord.fromRecord(b, CS), key -> account.findById(Text.number(text(key, 11))), 0, 11);
        customers = new CardDemoFile<>("CUSTDAT", "CustomerRecord", customer, e -> e.toRecord(CS),
                b -> CustomerRecord.fromRecord(b, CS), key -> customer.findById((int) Text.number(text(key, 9))), 0, 9);
        cards = new CardDemoFile<>("CARDDAT", "CardRecord", card, e -> e.toRecord(CS),
                b -> CardRecord.fromRecord(b, CS), key -> card.findById(text(key, 16)), 0, 16);
        cardsByAccount = new CardDemoFile<>("CARDAIX", "CardRecord", card, e -> e.toRecord(CS),
                b -> CardRecord.fromRecord(b, CS), null, 16, 11);
        crossReferences = new CardDemoFile<>("CCXREF", "CardXrefRecord", crossReference, e -> e.toRecord(CS),
                b -> CardXrefRecord.fromRecord(b, CS), key -> crossReference.findById(text(key, 16)), 0, 16);
        crossReferencesByAccount = new CardDemoFile<>("CXACAIX", "CardXrefRecord", crossReference,
                e -> e.toRecord(CS), b -> CardXrefRecord.fromRecord(b, CS), null, 25, 11);
        transactions = new CardDemoFile<>("TRANSACT", "TranRecord", transaction, e -> e.toRecord(CS),
                b -> TranRecord.fromRecord(b, CS), key -> transaction.findById(text(key, 16)), 0, 16);
    }

    private static String text(byte[] key, int width) {
        return Text.fit(new String(key, CS), width);
    }
}
