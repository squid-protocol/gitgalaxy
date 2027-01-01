package com.gitgalaxy.modernized.customerupdate;

import com.gitgalaxy.modernized.bank.FileAnswer;
import com.gitgalaxy.modernized.entity.vsam.OutputData;

import java.util.Set;

/** Changes a customer's name, address or both. A field that starts with a space counts as not given. */
public final class CustomerUpdate {

    private static final Set<String> TITLES = Set.of("Professor", "Mr", "Mrs", "Miss", "Ms", "Dr", "Drs", "Lord",
            "Sir", "Lady", "");
    private static final int LONGEST_TITLE = 9;

    /** The customer records the update works on. */
    public interface Customers {
        FileAnswer<OutputData> readForUpdate(String number);

        FileAnswer<OutputData> rewrite(OutputData customer);
    }

    public enum Failure {
        INVALID_TITLE("T"), NOT_FOUND("1"), READ_FAILED("2"), WRITE_FAILED("3"), NOTHING_TO_CHANGE("4");

        public final String code;

        Failure(String code) {
            this.code = code;
        }
    }

    /** The customer as stored, or why nothing was stored. */
    public record Outcome(OutputData customer, Failure failure) {
        static Outcome failed(Failure failure) {
            return new Outcome(null, failure);
        }

        public boolean isStored() {
            return failure == null;
        }
    }

    private final Customers customers;

    public CustomerUpdate(Customers customers) {
        this.customers = customers;
    }

    public Outcome update(String number, String name, String address) {
        if (!hasValidTitle(name)) {
            return Outcome.failed(Failure.INVALID_TITLE);
        }
        FileAnswer<OutputData> found = customers.readForUpdate(number);
        if (!found.isNormal()) {
            return Outcome.failed(found.isNotFound() ? Failure.NOT_FOUND : Failure.READ_FAILED);
        }
        if (!isGiven(name) && !isGiven(address)) {
            return Outcome.failed(Failure.NOTHING_TO_CHANGE);
        }
        OutputData customer = found.record();
        if (isGiven(name)) {
            customer.setCustomerName(name);
        }
        if (isGiven(address)) {
            customer.setCustomerAddress(address);
        }
        return customers.rewrite(customer).isNormal() ? new Outcome(customer, null)
                : Outcome.failed(Failure.WRITE_FAILED);
    }

    /** The first word is the title. Only nine letters of it are looked at, so "Professorial" passes. */
    private static boolean hasValidTitle(String name) {
        String word = name.split(" ", 2)[0];
        return TITLES.contains(word.substring(0, Math.min(word.length(), LONGEST_TITLE)));
    }

    private static boolean isGiven(String field) {
        return !field.startsWith(" ");
    }
}
