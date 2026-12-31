package com.gitgalaxy.modernized.cardupdate;

import com.gitgalaxy.modernized.online.Card;
import com.gitgalaxy.modernized.online.Text;

/** A card as the update screen holds it, every field at its full width. */
public record Details(String accountId, String cardNumber, String securityCode, String name, String expiryYear,
        String expiryMonth, String expiryDay, String activeStatus) {

    static final int WIDTH = 89;
    private static final int KEYS_WIDTH = 30;

    /** A card nothing is known of but its keys. */
    static Details of(String accountId, String cardNumber) {
        return parse(Text.fit(accountId + cardNumber, WIDTH));
    }

    static Details parse(String text) {
        return new Details(text.substring(0, 11), text.substring(11, 27), text.substring(27, 30),
                text.substring(30, 80), text.substring(80, 84), text.substring(84, 86), text.substring(86, 88),
                text.substring(88, 89));
    }

    String format() {
        return accountId + cardNumber + securityCode + name + expiryYear + expiryMonth + expiryDay + activeStatus;
    }

    /** The same keys with what the file says about the card; the name is shown in capitals. */
    Details with(Card card) {
        return new Details(accountId, cardNumber, card.securityCode(), Text.upperCase(card.embossedName()),
                card.expiryYear(), card.expiryMonth(), card.expiryDay(), card.activeStatus());
    }

    /** Capitals and small letters count as the same. */
    boolean saysTheSameAs(Details other) {
        return Text.upperCase(format().substring(KEYS_WIDTH))
                .equals(Text.upperCase(other.format().substring(KEYS_WIDTH)));
    }

    String expiryDate() {
        return expiryYear + "-" + expiryMonth + "-" + expiryDay;
    }
}
