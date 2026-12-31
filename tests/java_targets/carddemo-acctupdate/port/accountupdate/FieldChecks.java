package com.gitgalaxy.modernized.accountupdate;

import com.gitgalaxy.modernized.online.FieldCheck;
import com.gitgalaxy.modernized.online.Text;

/** The kinds of field there are. Each check marks the field and complains under its label, or answers true. */
final class FieldChecks {

    private static final String MISSING = " must be supplied.";

    private final TypedScreen typed;
    private final Findings findings;

    FieldChecks(TypedScreen typed, Findings findings) {
        this.typed = typed;
        this.findings = findings;
    }

    boolean required(FormField field, String label) {
        return !Text.isEmpty(typed.get(field)) || refuse(field, FieldCheck.BLANK, label + MISSING);
    }

    /** Source behaviour: a zero counts as nothing typed. */
    boolean yesOrNo(FormField field, String label) {
        String value = typed.get(field);
        if (Text.isEmpty(value) || value.equals("0")) {
            return refuse(field, FieldCheck.BLANK, label + MISSING);
        }
        return value.equals("Y") || value.equals("N") || refuse(field, FieldCheck.WRONG, label + " must be Y or N.");
    }

    boolean letters(FormField field, String label) {
        return required(field, label) && optionalLetters(field, label);
    }

    boolean optionalLetters(FormField field, String label) {
        String value = typed.get(field);
        return Text.isUnsent(value) || value.matches("[A-Za-z ]*")
                || refuse(field, FieldCheck.WRONG, label + " can have alphabets only.");
    }

    /** A number that fills its field and is not zero. */
    boolean number(FormField field, String label) {
        if (!required(field, label)) {
            return false;
        }
        String value = typed.get(field);
        if (!Text.isNumeric(value)) {
            return refuse(field, FieldCheck.WRONG, label + " must be all numeric.");
        }
        return !Text.isZeros(value) || refuse(field, FieldCheck.WRONG, label + " must not be zero.");
    }

    boolean amount(FormField field, String label) {
        return required(field, label)
                && (typed.amount(field).isPresent() || refuse(field, FieldCheck.WRONG, label + " is not valid"));
    }

    /** A phone number is optional, but not a part of it. */
    void phone(FormField area, FormField prefix, FormField line, String label) {
        if (Text.isEmpty(typed.get(area)) && Text.isEmpty(typed.get(prefix)) && Text.isEmpty(typed.get(line))) {
            return;
        }
        if (phonePart(area, label + ": Area code") && !UsCodes.isAreaCode(typed.get(area))) {
            refuse(area, FieldCheck.WRONG, label + ": Not valid North America general purpose area code");
        }
        phonePart(prefix, label + ": Prefix code");
        phonePart(line, label + ": Line number code");
    }

    private boolean phonePart(FormField field, String label) {
        String value = typed.get(field);
        if (!required(field, label)) {
            return false;
        }
        if (!Text.isNumeric(value)) {
            return refuse(field, FieldCheck.WRONG, label + " must be A " + field.width() + " digit number.");
        }
        return !Text.isZeros(value) || refuse(field, FieldCheck.WRONG, label + " cannot be zero");
    }

    private boolean refuse(FormField field, FieldCheck check, String complaint) {
        findings.refuse(field, check, complaint);
        return false;
    }
}
