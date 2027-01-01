package com.gitgalaxy.modernized.bank;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.entity.vsam.OutputData;
import com.gitgalaxy.modernized.repository.vsam.OutputDataRepository;

import java.util.Optional;

import org.springframework.stereotype.Component;

/** The CUSTOMER file over its repository: 16 key digits (sort code, customer number) after the eye-catcher. */
@Component
public class CustomerFile {

    static final String NAME = "CUSTOMER";
    private static final int KEY_AT = 4;
    private static final int KEY_LENGTH = 16;

    private final OutputDataRepository customers;

    public CustomerFile(OutputDataRepository customers) {
        this.customers = customers;
    }

    DetCics.Store<OutputData> store(CicsTask task) {
        if (CicsTask.undefinableFile(NAME) || task.undefinedInRegion(NAME)) {
            return DetCics.Store.undefined(BankTask.CHARSET);
        }
        return new DetCics.Store<OutputData>(customers::findAll, CustomerFile::bytes, CustomerFile::customer,
                e -> task.write(NAME, () -> customers.save(e)), e -> task.write(NAME, () -> customers.delete(e)),
                KEY_AT, KEY_LENGTH, BankTask.CHARSET)
                .withFindById(this::find).withLengths(CicsTask.recordLengths("OutputData"));
    }

    private Optional<OutputData> find(byte[] record) {
        return customers.findById(customer(record).getId());
    }

    static OutputData customer(byte[] record) {
        return OutputData.fromRecord(record, BankTask.CHARSET);
    }

    static byte[] bytes(OutputData customer) {
        return customer.toRecord(BankTask.CHARSET);
    }

    /** The file's key for a customer of the branch. */
    static byte[] key(int sortCode, String number) {
        return (Text.digits(sortCode, 6) + Text.fit(number, 10)).getBytes(BankTask.CHARSET);
    }
}
