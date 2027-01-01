package com.gitgalaxy.modernized.batchjob;

import com.gitgalaxy.modernized.entity.vsam.AccountRecord;
import com.gitgalaxy.modernized.entity.vsam.CardRecord;
import com.gitgalaxy.modernized.entity.vsam.CardXrefRecord;
import com.gitgalaxy.modernized.entity.vsam.CustomerRecord;
import com.gitgalaxy.modernized.entity.vsam.DisGroupRecord;
import com.gitgalaxy.modernized.entity.vsam.DisGroupRecordKey;
import com.gitgalaxy.modernized.entity.vsam.TranCatBalRecord;
import com.gitgalaxy.modernized.entity.vsam.TranCatBalRecordKey;
import com.gitgalaxy.modernized.entity.vsam.TranCatRecord;
import com.gitgalaxy.modernized.entity.vsam.TranCatRecordKey;
import com.gitgalaxy.modernized.entity.vsam.TranTypeRecord;
import com.gitgalaxy.modernized.entity.vsam.FdTrnxfileRec;
import com.gitgalaxy.modernized.entity.vsam.FdTrnxfileRecKey;
import com.gitgalaxy.modernized.entity.vsam.TranRecord;
import com.gitgalaxy.modernized.repository.vsam.AccountRecordRepository;
import com.gitgalaxy.modernized.repository.vsam.CardRecordRepository;
import com.gitgalaxy.modernized.repository.vsam.CardXrefRecordRepository;
import com.gitgalaxy.modernized.repository.vsam.CustomerRecordRepository;
import com.gitgalaxy.modernized.repository.vsam.DisGroupRecordRepository;
import com.gitgalaxy.modernized.repository.vsam.TranCatBalRecordRepository;
import com.gitgalaxy.modernized.repository.vsam.TranCatRecordRepository;
import com.gitgalaxy.modernized.repository.vsam.TranTypeRecordRepository;
import com.gitgalaxy.modernized.repository.vsam.FdTrnxfileRecRepository;
import com.gitgalaxy.modernized.repository.vsam.TranRecordRepository;

import java.nio.charset.Charset;

import org.springframework.stereotype.Component;

/** CardDemo's keyed files, as the batch jobs use them. */
@Component
public class Masters {

    private static final Charset CS = BatchStep.CHARSET;

    public final Master<CardRecord> cards;
    public final Master<CardXrefRecord> crossReferences;
    public final Master<CustomerRecord> customers;
    public final Master<AccountRecord> accounts;
    public final Master<TranCatBalRecord> categoryBalances;
    public final Master<TranRecord> transactions;
    /** The transactions sorted for statements: card number and transaction id together are the key. */
    public final Master<FdTrnxfileRec> transactionsByCard;
    /** Interest rates by account group, transaction type and category. */
    public final Master<DisGroupRecord> disclosureGroups;
    public final Master<TranTypeRecord> transactionTypes;
    public final Master<TranCatRecord> transactionCategories;

    public Masters(CardRecordRepository card, CardXrefRecordRepository crossReference,
            CustomerRecordRepository customer, AccountRecordRepository account,
            TranCatBalRecordRepository categoryBalance, TranRecordRepository transaction,
            FdTrnxfileRecRepository transactionByCard, DisGroupRecordRepository disclosureGroup,
            TranTypeRecordRepository transactionType, TranCatRecordRepository transactionCategory) {
        cards = new Master<>(150, 16, card::findAll, e -> e.toRecord(CS), b -> CardRecord.fromRecord(b, CS),
                card::save, card::findById);
        crossReferences = new Master<>(50, 16, crossReference::findAll, e -> e.toRecord(CS),
                b -> CardXrefRecord.fromRecord(b, CS), crossReference::save, crossReference::findById);
        customers = new Master<>(500, 9, customer::findAll, e -> e.toRecord(CS), b -> CustomerRecord.fromRecord(b, CS),
                customer::save, key -> customer.findById((int) number(key)));
        accounts = new Master<>(300, 11, account::findAll, e -> e.toRecord(CS), b -> AccountRecord.fromRecord(b, CS),
                account::save, key -> account.findById(number(key)));
        categoryBalances = new Master<>(50, 17, categoryBalance::findAll, e -> e.toRecord(CS),
                b -> TranCatBalRecord.fromRecord(b, CS), categoryBalance::save,
                key -> categoryBalance.findById(categoryBalanceKey(key)));
        transactions = new Master<>(350, 16, transaction::findAll, e -> e.toRecord(CS),
                b -> TranRecord.fromRecord(b, CS), transaction::save, transaction::findById);
        transactionsByCard = new Master<>(350, 32, transactionByCard::findAll, e -> e.toRecord(CS),
                b -> FdTrnxfileRec.fromRecord(b, CS), transactionByCard::save,
                key -> transactionByCard.findById(cardAndTransaction(key)));
        disclosureGroups = new Master<>(50, 16, disclosureGroup::findAll, e -> e.toRecord(CS),
                b -> DisGroupRecord.fromRecord(b, CS), disclosureGroup::save,
                key -> disclosureGroup.findById(disclosureGroupKey(key)));
        transactionTypes = new Master<>(60, 2, transactionType::findAll, e -> e.toRecord(CS),
                b -> TranTypeRecord.fromRecord(b, CS), transactionType::save, transactionType::findById);
        transactionCategories = new Master<>(60, 6, transactionCategory::findAll, e -> e.toRecord(CS),
                b -> TranCatRecord.fromRecord(b, CS), transactionCategory::save,
                key -> transactionCategory.findById(transactionCategoryKey(key)));
    }

    private static FdTrnxfileRecKey cardAndTransaction(String key) {
        FdTrnxfileRecKey id = new FdTrnxfileRecKey();
        id.setFdTrnxCard(key.substring(0, 16));
        id.setFdTrnxId(key.substring(16));
        return id;
    }

    private static TranCatBalRecordKey categoryBalanceKey(String key) {
        TranCatBalRecordKey id = new TranCatBalRecordKey();
        id.setTrancatAcctId(number(key.substring(0, 11)));
        id.setTrancatTypeCd(key.substring(11, 13));
        id.setTrancatCd((int) number(key.substring(13, 17)));
        return id;
    }

    private static DisGroupRecordKey disclosureGroupKey(String key) {
        DisGroupRecordKey id = new DisGroupRecordKey();
        id.setDisAcctGroupId(key.substring(0, 10));
        id.setDisTranTypeCd(key.substring(10, 12));
        id.setDisTranCatCd((int) number(key.substring(12, 16)));
        return id;
    }

    private static TranCatRecordKey transactionCategoryKey(String key) {
        TranCatRecordKey id = new TranCatRecordKey();
        id.setTranTypeCd(key.substring(0, 2));
        id.setTranCatCd((int) number(key.substring(2, 6)));
        return id;
    }

    /** The value of a zoned number: a character that is no digit counts for its low four bits. */
    static long number(String zoned) {
        long value = 0;
        for (char c : zoned.toCharArray()) {
            value = value * 10 + (c & 0x0F) % 10;
        }
        return value;
    }
}
