package com.gitgalaxy.modernized.accountupdate;

import com.gitgalaxy.modernized.online.Account;
import com.gitgalaxy.modernized.online.Customer;

import java.util.Map;

/** An account and its customer, as the update screen holds them. */
record Details(AccountDetails account, CustomerDetails customer) {

    static final int WIDTH = AccountDetails.WIDTH + CustomerDetails.WIDTH;
    static final Details BLANK = parse(" ".repeat(WIDTH));

    /** Details nothing is known of but the account's number. */
    static Details of(String accountId) {
        return parse(accountId + " ".repeat(WIDTH - accountId.length()));
    }

    static Details parse(String text) {
        return new Details(AccountDetails.parse(text.substring(0, AccountDetails.WIDTH)),
                CustomerDetails.parse(text.substring(AccountDetails.WIDTH)));
    }

    String format() {
        return account.format() + customer.format();
    }

    boolean saysTheSameAs(Details other) {
        return account.saysTheSameAs(other.account) && customer.saysTheSameAs(other.customer);
    }

    /** False when someone else has changed one of the two records since they were read. */
    boolean isStillIn(Account currentAccount, Customer currentCustomer) {
        return account.isStillIn(currentAccount) && customer.isStillIn(currentCustomer);
    }

    void fillIn(Map<FormField, String> screen) {
        account.fillIn(screen);
        customer.fillIn(screen);
    }
}
