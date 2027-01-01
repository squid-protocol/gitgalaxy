package com.gitgalaxy.modernized.accountdisplay;

import com.gitgalaxy.modernized.bank.BankTask;
import com.gitgalaxy.modernized.bank.Text;
import com.gitgalaxy.modernized.dto.contract.DelaccDfhcommarea;
import com.gitgalaxy.modernized.dto.contract.InqaccDfhcommarea;

/** Shows the account whose number the user types, and deletes the one on display. */
public final class AccountDisplay {

    private static final String NUMBER_NEEDED = "Please enter an account number.";
    private static final String NO_SUCH_ACCOUNT = "Sorry, but that account number was not found.";

    /** The services behind the screen. */
    public interface Accounts {
        InqaccDfhcommarea inquire(int number);

        DelaccDfhcommarea delete(int number);
    }

    private final Accounts accounts;

    public AccountDisplay(Accounts accounts) {
        this.accounts = accounts;
    }

    /** Answers the account to keep for the next step, or null when none was found or asked for. */
    public InqaccDfhcommarea inquire(AccountScreen screen) {
        if (Text.isEmpty(screen.typedNumber())) {
            screen.message(NUMBER_NEEDED);
            return null;
        }
        String number = BankTask.withoutPunctuation(screen.typedNumber());
        screen.setTypedNumber(number);
        if (!Text.isNumeric(number)) {
            screen.message(NUMBER_NEEDED);
            return null;
        }
        InqaccDfhcommarea account = accounts.inquire(Integer.parseInt(number));
        if (isMissing(account)) {
            screen.message(NO_SUCH_ACCOUNT);
            screen.showNoAccount();
        } else {
            screen.show(account);
            screen.message("If you wish to delete the Account press <PF5>.");
        }
        return account;
    }

    private static boolean isMissing(InqaccDfhcommarea account) {
        return account.getInqaccAccType().isBlank() && account.getInqaccIntRate().signum() == 0
                && account.getInqaccSuccess().equals("N");
    }

    /** Deletes the account on display, provided the last step had one. */
    public void delete(AccountScreen screen, boolean accountWasFound) {
        if (!accountWasFound) {
            screen.message(NUMBER_NEEDED);
            screen.askForNumber();
            return;
        }
        DelaccDfhcommarea reply = accounts.delete(screen.shownNumber());
        if (reply.getParmsSubpgmDelSuccess().equals("N")) {
            screen.message(reason(reply.getParmsSubpgmDelFailCd()) + " Account NOT deleted.");
            screen.showSortCode(reply.getParmsSubpgmScode());
        } else {
            screen.showNoAccount();
            screen.message("Account " + Text.digits(reply.getParmsSubpgmAccno(), 8) + " was successfully deleted.");
        }
    }

    private static String reason(String failure) {
        return switch (failure) {
            case "1" -> NO_SUCH_ACCOUNT;
            case "2" -> "Sorry, but a datastore error occurred.";
            default -> "Sorry, but a delete error occurred.";
        };
    }
}
