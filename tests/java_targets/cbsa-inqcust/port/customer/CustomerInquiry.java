package com.gitgalaxy.modernized.customer;

import com.gitgalaxy.modernized.customer.CustomerFile.Previous;
import com.gitgalaxy.modernized.customer.CustomerFile.Read;
import com.gitgalaxy.modernized.customer.CustomerFile.Status;
import com.gitgalaxy.modernized.customer.InquiryStatus.Failure;
import java.util.Optional;
import java.util.OptionalLong;
import java.util.function.Supplier;

/**
 * Looks a customer up by number (CBSA's INQCUST). Two numbers are special: {@link #RANDOM} asks for a random existing
 * customer, {@link #LAST} for the customer with the highest number on file.
 */
public final class CustomerInquiry {

    public static final long RANDOM = 0L;
    public static final long LAST = CustomerKey.MAX_NUMBER;

    static final int UNAVAILABLE_RETRIES = 100;
    static final int RANDOM_ATTEMPTS = 1000;

    /** Random customer numbers between 1 and the last one; the second and later draws continue the same sequence. */
    public interface RandomNumbers {
        long first(long lastNumber);

        long next(long lastNumber);
    }

    /** What the inquiry cannot handle itself: the incident is reported and the task ends abnormally. */
    public interface Incidents {
        RuntimeException readFailed(CustomerKey key, Read read, boolean onRetry);
    }

    /** The customer found, if any; `clearNameAndAddress` when an ordinary number was not on file. */
    public record Result(Optional<Customer> customer, boolean clearNameAndAddress) {
        static Result none() {
            return new Result(Optional.empty(), false);
        }
    }

    private final CustomerFile file;
    private final RandomNumbers random;
    private final Incidents incidents;

    public CustomerInquiry(CustomerFile file, RandomNumbers random, Incidents incidents) {
        this.file = file;
        this.random = random;
        this.incidents = incidents;
    }

    /** The customer `requested` of the branch `sortCode`; `status` reports the outcome as it develops. */
    public Result inquire(int sortCode, long requested, InquiryStatus status) {
        status.reset();
        CustomerKey key = new CustomerKey(sortCode, CustomerKey.tenDigits(requested));
        long last = 0;
        if (requested == RANDOM || requested == LAST) {
            OptionalLong found = lastCustomerNumber(status);
            if (found.isEmpty()) {
                return Result.none();
            }
            last = found.getAsLong();
            key = key.withNumber(last);
        }
        if (requested == RANDOM) {
            key = key.withNumber(random.first(last));
        }
        int redraws = 0;
        boolean retriedLast = false;
        while (true) {
            Read read = whileUnavailable(key);
            if (read.status() == Status.NORMAL) {
                status.found();
                return new Result(Optional.of(read.customer()), false);
            }
            boolean notFound = read.status() == Status.NOT_FOUND;
            if (notFound && requested == RANDOM) {
                if (redraws < RANDOM_ATTEMPTS) {
                    redraws++;
                    key = key.withNumber(random.next(last));
                    continue;
                }
                status.failed(Failure.NOT_FOUND);
                return Result.none();
            }
            if (notFound && requested == LAST && !retriedLast) {
                // the last customer was just deleted? Browse again -- for its effect on the status only: the number
                // read again is the one found first
                lastCustomerNumber(status);
                retriedLast = true;
                continue;
            }
            if (notFound && requested != LAST) {
                status.failed(Failure.NOT_FOUND);
                return new Result(Optional.empty(), true);
            }
            throw incidents.readFailed(key, read, retriedLast);
        }
    }

    /** The highest customer number on file (any branch), or empty -- the status then says the lookup failed. */
    OptionalLong lastCustomerNumber(InquiryStatus status) {
        if (retried(file::startBrowseAtEnd) != Status.NORMAL) {
            status.failed(Failure.LAST_CUSTOMER_UNKNOWN);
            return OptionalLong.empty();
        }
        Previous last = file.readPrevious();
        for (int attempt = 1; attempt <= UNAVAILABLE_RETRIES && last.status() == Status.SYSTEM_UNAVAILABLE; attempt++) {
            file.pauseBeforeRetry();
            last = file.readPrevious();
        }
        if (last.status() != Status.NORMAL) {
            status.failed(Failure.LAST_CUSTOMER_UNKNOWN);
            return OptionalLong.empty();
        }
        Status ended = file.endBrowse();
        // only an unavailable file system fails the lookup here; any other failure to end the browse is ignored
        if (ended == Status.SYSTEM_UNAVAILABLE && retried(() -> Status.SYSTEM_UNAVAILABLE, file::endBrowse) != Status.NORMAL) {
            status.failed(Failure.LAST_CUSTOMER_UNKNOWN);
            return OptionalLong.empty();
        }
        status.succeeded();
        return OptionalLong.of(last.number());
    }

    private Read whileUnavailable(CustomerKey key) {
        Read read = file.read(key);
        for (int attempt = 1; attempt <= UNAVAILABLE_RETRIES && read.status() == Status.SYSTEM_UNAVAILABLE; attempt++) {
            file.pauseBeforeRetry();
            read = file.read(key);
        }
        return read;
    }

    private Status retried(Supplier<Status> command) {
        return retried(command, command);
    }

    /** `first` (already issued, or issued now), then `again` after a pause while the file system is unavailable. */
    private Status retried(Supplier<Status> first, Supplier<Status> again) {
        Status s = first.get();
        for (int attempt = 1; attempt <= UNAVAILABLE_RETRIES && s == Status.SYSTEM_UNAVAILABLE; attempt++) {
            file.pauseBeforeRetry();
            s = again.get();
        }
        return s;
    }
}
