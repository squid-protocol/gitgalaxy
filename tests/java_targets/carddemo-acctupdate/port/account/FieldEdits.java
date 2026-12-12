package com.gitgalaxy.modernized.account;

import static com.gitgalaxy.modernized.account.AccountUpdate.absent;
import static com.gitgalaxy.modernized.account.AccountUpdate.pad;
import static com.gitgalaxy.modernized.account.AccountUpdate.spaces;
import static com.gitgalaxy.modernized.account.AccountUpdate.trim;
import static com.gitgalaxy.modernized.account.UpdateScreen.Item.*;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.temporal.ChronoUnit;
import java.util.Map;
import java.util.Set;

/** What a typed map means, and the rules each changed value must pass, in the order they report. */
final class FieldEdits {

    private static final String SIGN_POSITIVE = "{ABCDEFGHI";
    private static final String SIGN_NEGATIVE = "}JKLMNOPQR";

    /** North American general purpose area codes (CSLKPCDY VALID-GENERAL-PURP-CODE). */
    private static final Set<String> AREA_CODES = codes(
            "201 202 203 204 205 206 207 208 209 210 212 213 214 215 216 217 218 219 220 223 224 225 226 "
            + "228 229 231 234 236 239 240 242 246 248 249 250 251 252 253 254 256 260 262 264 267 268 269 "
            + "270 272 276 279 281 284 289 301 302 303 304 305 306 307 308 309 310 312 313 314 315 316 317 "
            + "318 319 320 321 323 325 326 330 331 332 334 336 337 339 340 341 343 345 346 347 351 352 360 "
            + "361 364 365 367 368 380 385 386 401 402 403 404 405 406 407 408 409 410 412 413 414 415 416 "
            + "417 418 419 423 424 425 430 431 432 434 435 437 438 440 441 442 443 445 447 448 450 458 463 "
            + "464 469 470 473 474 475 478 479 480 484 501 502 503 504 505 506 507 508 509 510 512 513 514 "
            + "515 516 517 518 519 520 530 531 534 539 540 541 548 551 559 561 562 563 564 567 570 571 572 "
            + "573 574 575 579 580 581 582 585 586 587 601 602 603 604 605 606 607 608 609 610 612 613 614 "
            + "615 616 617 618 619 620 623 626 628 629 630 631 636 639 640 641 646 647 649 650 651 656 657 "
            + "658 659 660 661 662 664 667 669 670 671 672 678 680 681 682 683 684 689 701 702 703 704 705 "
            + "706 707 708 709 712 713 714 715 716 717 718 719 720 721 724 725 726 727 731 732 734 737 740 "
            + "742 743 747 753 754 757 758 760 762 763 765 767 769 770 771 772 773 774 775 778 779 780 781 "
            + "782 784 785 786 787 801 802 803 804 805 806 807 808 809 810 812 813 814 815 816 817 818 819 "
            + "820 825 826 828 829 830 831 832 838 839 840 843 845 847 848 849 850 854 856 857 858 859 860 "
            + "862 863 864 865 867 868 869 870 872 873 876 878 901 902 903 904 905 906 907 908 909 910 912 "
            + "913 914 915 916 917 918 919 920 925 928 929 930 931 934 936 937 938 939 940 941 943 945 947 "
            + "948 949 951 952 954 956 959 970 971 972 973 978 979 980 983 984 985 986 989 ");

    /** US state and territory codes (CSLKPCDY VALID-US-STATE-CODE). */
    private static final Set<String> STATES = codes(
            "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM "
            + "NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC AS GU MP PR VI ");

    /** State code with the first two zip digits (CSLKPCDY VALID-US-STATE-ZIP-CD2-COMBO). */
    private static final Set<String> STATE_ZIPS = codes(
            "AA34 AE90 AE91 AE92 AE93 AE94 AE95 AE96 AE97 AE98 AK99 AL35 AL36 AP96 AR71 AR72 AS96 AZ85 "
            + "AZ86 CA90 CA91 CA92 CA93 CA94 CA95 CA96 CO80 CO81 CT60 CT61 CT62 CT63 CT64 CT65 CT66 CT67 "
            + "CT68 CT69 DC20 DC56 DC88 DE19 FL32 FL33 FL34 FM96 GA30 GA31 GA39 GU96 HI96 IA50 IA51 IA52 "
            + "ID83 IL60 IL61 IL62 IN46 IN47 KS66 KS67 KY40 KY41 KY42 LA70 LA71 MA10 MA11 MA12 MA13 MA14 "
            + "MA15 MA16 MA17 MA18 MA19 MA20 MA21 MA22 MA23 MA24 MA25 MA26 MA27 MA55 MD20 MD21 ME39 ME40 "
            + "ME41 ME42 ME43 ME44 ME45 ME46 ME47 ME48 ME49 MH96 MI48 MI49 MN55 MN56 MO63 MO64 MO65 MO72 "
            + "MP96 MS38 MS39 MT59 NC27 NC28 ND58 NE68 NE69 NH30 NH31 NH32 NH33 NH34 NH35 NH36 NH37 NH38 "
            + "NJ70 NJ71 NJ72 NJ73 NJ74 NJ75 NJ76 NJ77 NJ78 NJ79 NJ80 NJ81 NJ82 NJ83 NJ84 NJ85 NJ86 NJ87 "
            + "NJ88 NJ89 NM87 NM88 NV88 NV89 NY50 NY54 NY63 NY10 NY11 NY12 NY13 NY14 OH43 OH44 OH45 OK73 "
            + "OK74 OR97 PA15 PA16 PA17 PA18 PA19 PR60 PR61 PR62 PR63 PR64 PR65 PR66 PR67 PR68 PR69 PR70 "
            + "PR71 PR72 PR73 PR74 PR75 PR76 PR77 PR78 PR79 PR90 PR91 PR92 PR93 PR94 PR95 PR96 PR97 PR98 "
            + "PW96 RI28 RI29 SC29 SD57 TN37 TN38 TX73 TX75 TX76 TX77 TX78 TX79 TX88 UT84 VA20 VA22 VA23 "
            + "VA24 VI80 VI82 VI83 VI84 VI85 VT50 VT51 VT52 VT53 VT54 VT56 VT57 VT58 VT59 WA98 WA99 WI53 "
            + "WI54 WV24 WV25 WV26 WY82 WY83 ");

    private static Set<String> codes(String list) {
        return Set.of(list.trim().split(" +"));
    }

    private final AccountUpdate.Numbers numbers;
    private final AccountUpdate.Turn turn;
    private final LocalDate today;

    FieldEdits(AccountUpdate.Numbers numbers, AccountUpdate.Turn turn, LocalDate today) {
        this.numbers = numbers;
        this.turn = turn;
        this.today = today;
    }

    // ---- from the typed map ----

    /** '*' or blank means the field was not given (low-values). */
    static String typedOrLow(Map<String, String> typed, String field, int width) {
        String value = typed.get(field);
        value = value == null ? "\0".repeat(width) : pad(value, width);
        boolean none = value.equals(pad("*", width)) || value.equals(spaces(width));
        return none ? "\0".repeat(width) : value;
    }

    /** `previous` is the last turn's typed values: the phone punctuation is carried over from it. */
    static void copyTyped(Map<String, String> t, AccountUpdate.Details previous, AccountUpdate.Details d,
            AccountUpdate.Turn turn, AccountUpdate.Numbers numbers) {
        d.status = typedOrLow(t, "ACSTTUS", 1);
        d.creditLimit = amountTyped(t, ACRDLIM, numbers, turn, d.creditLimit);
        d.cashLimit = amountTyped(t, ACSHLIM, numbers, turn, d.cashLimit);
        d.currBal = amountTyped(t, ACURBAL, numbers, turn, d.currBal);
        d.cycCredit = amountTyped(t, ACRCYCR, numbers, turn, d.cycCredit);
        d.cycDebit = amountTyped(t, ACRCYDB, numbers, turn, d.cycDebit);
        d.openDate = dateTyped(t, "OPN");
        d.expiryDate = dateTyped(t, "EXP");
        d.reissueDate = dateTyped(t, "RIS");
        d.groupId = typedOrLow(t, "AADDGRP", 10);
        d.custId = typedOrLow(t, "ACSTNUM", 9);
        d.ssn = typedOrLow(t, "ACTSSN1", 3) + typedOrLow(t, "ACTSSN2", 2) + typedOrLow(t, "ACTSSN3", 4);
        d.dob = dateTyped(t, "DOB");
        d.fico = typedOrLow(t, "ACSTFCO", 3);
        d.first = typedOrLow(t, "ACSFNAM", 25);
        d.middle = typedOrLow(t, "ACSMNAM", 25);
        d.last = typedOrLow(t, "ACSLNAM", 25);
        d.address1 = typedOrLow(t, "ACSADL1", 50);
        d.address2 = typedOrLow(t, "ACSADL2", 50);
        d.city = typedOrLow(t, "ACSCITY", 50);
        d.state = typedOrLow(t, "ACSSTTE", 2);
        d.country = typedOrLow(t, "ACSCTRY", 3);
        // The screen holds 5 characters, the field 10: a zip not given is low-values throughout.
        String zip = typedOrLow(t, "ACSZIPC", 5);
        d.zip = zip.charAt(0) == '\0' ? "\0".repeat(10) : pad(zip, 10);
        d.phone1 = phoneTyped(t, "ACSPH1", previous.phone1);
        d.phone2 = phoneTyped(t, "ACSPH2", previous.phone2);
        d.govtId = typedOrLow(t, "ACSGOVT", 20);
        d.eftId = typedOrLow(t, "ACSEFTC", 10);
        d.priHolder = typedOrLow(t, "ACSPFLG", 1);
    }

    private static String amountTyped(Map<String, String> t, UpdateScreen.Item item,
            AccountUpdate.Numbers numbers, AccountUpdate.Turn turn, String otherwise) {
        String typed = typedOrLow(t, item.name(), 15);
        turn.amounts.put(item, typed);
        BigDecimal amount = numbers.amount(typed);
        return amount == null ? otherwise : stored(amount);
    }

    private static String dateTyped(Map<String, String> t, String stem) {
        return typedOrLow(t, stem + "YEAR", 4) + typedOrLow(t, stem + "MON", 2) + typedOrLow(t, stem + "DAY", 2);
    }

    /** (aaa)bbb-cccc: the punctuation is whatever the shown record had. */
    private static String phoneTyped(Map<String, String> t, String stem, String shown) {
        return shown.charAt(0) + typedOrLow(t, stem + "A", 3) + shown.charAt(4) + typedOrLow(t, stem + "B", 3)
                + shown.charAt(8) + typedOrLow(t, stem + "C", 4) + shown.substring(13, 15);
    }

    // ---- money: S9(10)V99, sign carried on the last digit ----

    static String stored(BigDecimal amount) {
        long cents = amount.movePointRight(2).longValue();
        String digits = String.format(java.util.Locale.ROOT, "%012d", Math.abs(cents) % 1_000_000_000_000L);
        String signs = cents < 0 ? SIGN_NEGATIVE : SIGN_POSITIVE;
        return digits.substring(0, 11) + signs.charAt(digits.charAt(11) - '0');
    }

    static BigDecimal money(String stored) {
        long cents = 0;
        boolean negative = false;
        for (char c : stored.toCharArray()) {
            int positive = SIGN_POSITIVE.indexOf(c);
            int minus = SIGN_NEGATIVE.indexOf(c);
            negative |= minus >= 0;
            int digit = positive >= 0 ? positive : minus >= 0 ? minus : Character.isDigit(c) ? c - '0' : 0;
            cents = cents * 10 + digit;
        }
        return BigDecimal.valueOf(negative ? -cents : cents, 2);
    }

    static boolean numeric(String value) {
        return !value.isEmpty() && value.chars().allMatch(c -> c >= '0' && c <= '9');
    }

    // ---- the edits ----

    void editAll(AccountUpdate.Details d) {
        yesNo(ACSTTUS, "Account Status", d.status);
        date(OPNYEAR, OPNMON, OPNDAY, "Open Date", d.openDate);
        signedAmount(ACRDLIM, "Credit Limit");
        date(EXPYEAR, EXPMON, EXPDAY, "Expiry Date", d.expiryDate);
        signedAmount(ACSHLIM, "Cash Credit Limit");
        date(RISYEAR, RISMON, RISDAY, "Reissue Date", d.reissueDate);
        signedAmount(ACURBAL, "Current Balance");
        signedAmount(ACRCYCR, "Current Cycle Credit Limit");
        signedAmount(ACRCYDB, "Current Cycle Debit Limit");
        ssn(d.ssn);
        date(DOBYEAR, DOBMON, DOBDAY, "Date of Birth", d.dob);
        if (turn.flag(DOBYEAR) == AccountUpdate.Flag.VALID && turn.flag(DOBMON) == AccountUpdate.Flag.VALID
                && turn.flag(DOBDAY) == AccountUpdate.Flag.VALID) {
            notInTheFuture("Date of Birth", d.dob);
        }
        if (number(ACSTFCO, "FICO Score", d.fico, 3)) {
            int score = Integer.parseInt(d.fico);
            if (score < 300 || score > 850) {
                fail(ACSTFCO, "FICO Score", ": should be between 300 and 850");
            }
        }
        letters(ACSFNAM, "First Name", d.first, true);
        letters(ACSMNAM, "Middle Name", d.middle, false);
        letters(ACSLNAM, "Last Name", d.last, true);
        mandatory(ACSADL1, "Address Line 1", d.address1);
        boolean stateGood = letters(ACSSTTE, "State", d.state, true);
        if (stateGood && !STATES.contains(d.state)) {
            fail(ACSSTTE, "State", ": is not a valid state code");
            stateGood = false;
        }
        boolean zipGood = number(ACSZIPC, "Zip", d.zip.substring(0, 5), 5);
        letters(ACSCITY, "City", d.city, true);
        letters(ACSCTRY, "Country", d.country, true);
        phone(ACSPH1A, ACSPH1B, ACSPH1C, "Phone Number 1", d.phone1);
        phone(ACSPH2A, ACSPH2B, ACSPH2C, "Phone Number 2", d.phone2);
        number(ACSEFTC, "EFT Account Id", d.eftId, 10);
        yesNo(ACSPFLG, "Primary Card Holder", d.priHolder);
        if (stateGood && zipGood && !STATE_ZIPS.contains(d.state + d.zip.substring(0, 2))) {
            turn.inputError = true;
            turn.flags.put(ACSSTTE, AccountUpdate.Flag.NOT_OK);
            turn.flags.put(ACSZIPC, AccountUpdate.Flag.NOT_OK);
            turn.say("Invalid zip code for state");
        }
    }

    private void report(UpdateScreen.Item item, AccountUpdate.Flag flag, String name, String complaint) {
        turn.inputError = true;
        turn.flags.put(item, flag);
        // Source defect, kept: the name field holds 25 characters, so a longer name loses its end.
        turn.say(AccountUpdate.cut(trim(AccountUpdate.cut(name, 25)) + complaint, 75));
    }

    private void fail(UpdateScreen.Item item, String name, String complaint) {
        report(item, AccountUpdate.Flag.NOT_OK, name, complaint);
    }

    private void missing(UpdateScreen.Item item, String name, String complaint) {
        report(item, AccountUpdate.Flag.BLANK, name, complaint);
    }

    private boolean mandatory(UpdateScreen.Item item, String name, String value) {
        if (absent(value) || trim(value).isEmpty()) {
            missing(item, name, " must be supplied.");
            return false;
        }
        return true;
    }

    private void yesNo(UpdateScreen.Item item, String name, String value) {
        if (absent(value) || value.equals("0")) {
            missing(item, name, " must be supplied.");
        } else if (!value.equals("Y") && !value.equals("N")) {
            fail(item, name, " must be Y or N.");
        }
    }

    private boolean letters(UpdateScreen.Item item, String name, String value, boolean required) {
        if (absent(value) || trim(value).isEmpty()) {
            if (required) {
                missing(item, name, " must be supplied.");
            }
            return !required;
        }
        if (!value.chars().allMatch(c -> c == ' ' || c >= 'A' && c <= 'Z' || c >= 'a' && c <= 'z')) {
            fail(item, name, " can have alphabets only.");
            return false;
        }
        return true;
    }

    private boolean number(UpdateScreen.Item item, String name, String value, int width) {
        if (!mandatory(item, name, value)) {
            return false;
        }
        if (!numeric(value.substring(0, width))) {
            fail(item, name, " must be all numeric.");
        } else if (value.substring(0, width).chars().allMatch(c -> c == '0')) {
            fail(item, name, " must not be zero.");
        } else {
            return true;
        }
        return false;
    }

    private void signedAmount(UpdateScreen.Item item, String name) {
        String value = turn.amounts.get(item);
        if (absent(value)) {
            missing(item, name, " must be supplied.");
        } else if (numbers.amount(value) == null) {
            fail(item, name, " is not valid");
        }
    }

    private void ssn(String ssn) {
        String first = ssn.substring(0, 3);
        if (number(ACTSSN1, "SSN: First 3 chars", first, 3)) {
            int area = Integer.parseInt(first);
            if (area == 0 || area == 666 || area >= 900) {
                fail(ACTSSN1, "SSN: First 3 chars", ": should not be 000, 666, or between 900 and 999");
            }
        }
        number(ACTSSN2, "SSN 4th & 5th chars", ssn.substring(3, 5), 2);
        number(ACTSSN3, "SSN Last 4 chars", ssn.substring(5, 9), 4);
    }

    private void phone(UpdateScreen.Item area, UpdateScreen.Item prefix, UpdateScreen.Item line, String name,
            String phone) {
        String a = phone.substring(1, 4);
        String b = phone.substring(5, 8);
        String c = phone.substring(9, 13);
        // The third test reads the area code again, not the line number (a defect kept from the source).
        if (absent(a) && absent(b) && (a.equals("   ") || c.equals("\0\0\0\0"))) {
            return;
        }
        if (phonePart(area, name, a, "Area code") && !AREA_CODES.contains(a)) {
            fail(area, name, ": Not valid North America general purpose area code");
        }
        phonePart(prefix, name, b, "Prefix code");
        phonePart(line, name, c, "Line number code");
    }

    private boolean phonePart(UpdateScreen.Item item, String name, String value, String part) {
        if (absent(value)) {
            missing(item, name, ": " + part + " must be supplied.");
        } else if (!numeric(value)) {
            fail(item, name, ": " + part + " must be A " + value.length() + " digit number.");
        } else if (Integer.parseInt(value) == 0) {
            fail(item, name, ": " + part + " cannot be zero");
        } else {
            return true;
        }
        return false;
    }

    // ---- dates ----

    /**
     * Year, month and day are judged in turn, then together, then by the date service. A date the parts accept
     * ends with all three marked valid again even after the service refused it (the source's last statement);
     * the input error and its message stand.
     */
    private void date(UpdateScreen.Item year, UpdateScreen.Item month, UpdateScreen.Item day, String name,
            String ccyymmdd) {
        String yy = ccyymmdd.substring(0, 4);
        String mm = ccyymmdd.substring(4, 6);
        String dd = ccyymmdd.substring(6, 8);
        boolean yearGood = false;
        if (absent(yy)) {
            missing(year, name, " : Year must be supplied.");
        } else if (!numeric(yy)) {
            fail(year, name, " must be 4 digit number.");
        } else if (!yy.startsWith("19") && !yy.startsWith("20")) {
            fail(year, name, " : Century is not valid.");
        } else {
            yearGood = true;
        }
        int monthValue = zoned(mm);
        boolean monthGood = false;
        if (absent(mm)) {
            missing(month, name, " : Month must be supplied.");
        } else if (monthValue < 1 || monthValue > 12 || numbers.number(mm) == null) {
            fail(month, name, ": Month must be a number between 1 and 12.");
        } else {
            monthGood = true;
        }
        boolean dayGood = false;
        int dayValue = zoned(dd);
        if (absent(dd)) {
            missing(day, name, " : Day must be supplied.");
        } else if (numbers.number(dd) == null) {
            fail(day, name, ":day must be a number between 1 and 31.");
        } else {
            dayValue = Math.abs(numbers.number(dd).intValue()) % 100;
            dd = String.format(java.util.Locale.ROOT, "%02d", dayValue);
            if (dayValue < 1 || dayValue > 31) {
                fail(day, name, ":day must be a number between 1 and 31.");
            } else {
                dayGood = true;
            }
        }
        boolean longMonth = Set.of(1, 3, 5, 7, 8, 10, 12).contains(monthValue);
        if (!longMonth && dayValue == 31) {
            fail(day, name, ":Cannot have 31 days in this month.");
            turn.flags.put(month, AccountUpdate.Flag.NOT_OK);
            return;
        }
        if (monthValue == 2 && dayValue == 30) {
            fail(day, name, ":Cannot have 30 days in this month.");
            turn.flags.put(month, AccountUpdate.Flag.NOT_OK);
            return;
        }
        if (monthValue == 2 && dayValue == 29) {
            int divisor = zoned(yy.substring(2)) == 0 ? 400 : 4;
            if (zoned(yy) % divisor != 0) {
                fail(day, name, ":Not a leap year.Cannot have 29 days in this month.");
                turn.flags.put(month, AccountUpdate.Flag.NOT_OK);
                turn.flags.put(year, AccountUpdate.Flag.NOT_OK);
                return;
            }
        }
        if (!(yearGood && monthGood && dayGood)) {
            return;
        }
        AccountUpdate.DateCheck check = numbers.checkDate(yy + mm + dd);
        if (zoned(check.severity()) != 0) {
            fail(day, name, " validation error Sev code: " + check.severity() + " Message code: "
                    + check.messageNumber());
        }
        turn.flags.remove(year);
        turn.flags.remove(month);
        turn.flags.remove(day);
    }

    /** The digits of an unsigned zoned item; a space counts as zero. */
    private static int zoned(String value) {
        int number = 0;
        for (char c : value.toCharArray()) {
            number = number * 10 + (c >= '0' && c <= '9' ? c - '0' : 0);
        }
        return number;
    }

    private void notInTheFuture(String name, String ccyymmdd) {
        LocalDate born = LocalDate.of(zoned(ccyymmdd.substring(0, 4)), zoned(ccyymmdd.substring(4, 6)), 1)
                .plus(zoned(ccyymmdd.substring(6, 8)) - 1L, ChronoUnit.DAYS);
        if (!today.isAfter(born)) {
            fail(DOBDAY, name, ":cannot be in the future ");
            turn.flags.put(DOBMON, AccountUpdate.Flag.NOT_OK);
            turn.flags.put(DOBYEAR, AccountUpdate.Flag.NOT_OK);
        }
    }
}
