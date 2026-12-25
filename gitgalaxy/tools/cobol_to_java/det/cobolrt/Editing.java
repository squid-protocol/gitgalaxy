package __PACKAGE__.cobolrt;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.concurrent.ConcurrentHashMap;

/** #3827: a number rendered through a numeric-edited PICTURE as COBOL renders it -- Z / * zero suppression,
 *  9, the `.` and `,` insertion characters (which one is the decimal point follows DECIMAL-POINT IS COMMA),
 *  a trailing or leading fixed - / +, CR / DB, the currency sign, B, 0 and /. #3933: floating insertion
 *  strings (`$$$,$$9.99`, `+++9`, `---9`, `III,II9.99`) float the sign or currency string to just left of
 *  the first significant digit. `currency` is the program's CURRENCY SIGN string ('EUR ', 'INR ', 'Rs'):
 *  it replaces `$` or the declared PICTURE SYMBOL (any character that is no editing symbol: U, I, K, or a
 *  one-character sign); null keeps the PICTURE's own character. Porting rules require it for edited fields. */
final class Editing {
    private Editing() {}

    /** The PICTURE's editing symbols; any other character is its currency symbol (#3933). */
    private static final String EDITING = "9Z*.,+-CRDBV0/$";

    private static final ConcurrentHashMap<String, ParsedPic> PIC_CACHE = new ConcurrentHashMap<>();

    private static final class ParsedPic {
        final String pic;
        final char symbol;
        final char decChar;
        final int decIdx;
        final char floating;
        final int floatStart;
        final int floatEnd;
        final int digits;
        final int scale;
        final boolean allFloating;
        final boolean hasZOrStar;
        final boolean hasStar;
        final boolean allSuppressed;  // every digit position is Z, or every one is *
        final int suppressFrom;  // the first Z or *; the PICTURE's length when it has none

        ParsedPic(String rawPic, boolean decimalComma) {
            String expanded = expand(rawPic);
            char sym = '$';
            for (int i = 0; i < expanded.length(); i++) {
                if (EDITING.indexOf(expanded.charAt(i)) == -1) {
                    sym = expanded.charAt(i);
                    break;
                }
            }
            this.symbol = sym;
            this.pic = sym == '$' ? expanded : expanded.replace(sym, '$');
            this.decChar = decimalComma ? ',' : '.';
            int di = this.pic.indexOf('V');
            if (di == -1) di = this.pic.indexOf(this.decChar);
            if (di == -1) di = this.pic.length();
            this.decIdx = di;

            char fl = 0;
            int fs = -1;
            int fe = -1;
            for (char f : new char[] {'$', '+', '-'}) {
                int a = this.pic.indexOf(f);
                if (a == -1) continue;
                int b = a;
                int n = 1;
                for (int i = a + 1; i < this.pic.length(); i++) {
                    char c = this.pic.charAt(i);
                    if (c == f) {
                        b = i;
                        n++;
                    } else if (",.B0/".indexOf(c) == -1) {
                        break;
                    }
                }
                if (n >= 2) {
                    fl = f;
                    fs = a;
                    fe = b;
                    break;
                }
            }
            this.floating = fl;
            this.floatStart = fs;
            this.floatEnd = fe;

            int dig = 0;
            int sc = 0;
            boolean af = fl != 0;
            boolean hz = false;
            boolean hs = false;
            for (int i = 0; i < this.pic.length(); i++) {
                char c = this.pic.charAt(i);
                if (c == 'Z') hz = true;
                else if (c == '*') hs = true;
                boolean floatDigit = fl != 0 && c == fl && i > fs && i <= fe;
                if (c == '9' || c == 'Z' || c == '*' || floatDigit) {
                    dig++;
                    if (i > di) sc++;
                    if (!floatDigit) af = false;
                }
            }
            this.digits = dig;
            this.scale = sc;
            this.allFloating = af;
            this.hasZOrStar = hz || hs;
            this.hasStar = hs;
            this.allSuppressed = this.hasZOrStar && fl == 0 && this.pic.indexOf('9') == -1;
            int from = 0;
            while (from < this.pic.length() && this.pic.charAt(from) != 'Z' && this.pic.charAt(from) != '*') from++;
            this.suppressFrom = from;
        }
    }

    private static ParsedPic parsePic(String pic, boolean decimalComma) {
        String key = (decimalComma ? "C:" : "P:") + pic;
        ParsedPic cached = PIC_CACHE.get(key);
        if (cached != null) return cached;
        return PIC_CACHE.computeIfAbsent(key, k -> new ParsedPic(pic, decimalComma));
    }

    static String format(String pic, BigDecimal value, boolean decimalComma, String currency) {
        return format(pic, value, decimalComma, currency, null, false);
    }

    /** As above; `rawDigits` (#4662), when not null, are the digit characters of the PICTURE's digit positions as the
     *  oracle gets them from a zoned item holding non-digits (cob_move_display_to_edited feeds the bytes as they
     *  are, suppressing only a '0'), `negative` the sign then. */
    // [rule RT-EDIT-CURRENCY-SIGN] [rule RT-EDIT-FLOATING-INSERTION] [rule RT-EDIT-NONDIGIT-SENDER] [rule RT-EDIT-NUMERIC-EDITING]
    static String format(String pic, BigDecimal value, boolean decimalComma, String currency, String rawDigits,
                         boolean negative) {
        ParsedPic pp = parsePic(pic, decimalComma);
        if (value == null) return expand(pic).replaceAll("[9Z*]", "0");
        pic = pp.pic;
        String cur = currency != null ? currency : String.valueOf(pp.symbol);
        boolean neg = rawDigits != null ? negative : value.signum() < 0;
        BigDecimal abs = value.abs();

        int digits = pp.digits;
        int scale = pp.scale;
        char decChar = pp.decChar;
        int decIdx = pp.decIdx;
        char floating = pp.floating;
        int floatStart = pp.floatStart;
        int floatEnd = pp.floatEnd;
        boolean allFloating = pp.allFloating;

        String raw = rawDigits != null ? rawDigits
                : abs.setScale(scale, RoundingMode.HALF_UP).toPlainString().replace(".", "");
        if (raw.length() < digits) raw = "0".repeat(digits - raw.length()) + raw;
        else if (raw.length() > digits) raw = raw.substring(raw.length() - digits);

        // one output string per PICTURE position: a floating symbol is placed after the positions it passes
        String[] cells = new String[pic.length()];
        String floatText = floating == '$' ? cur : floating == '+' ? (neg ? "-" : "+") : (neg ? "-" : " ");
        boolean floatSuppression = floating != 0;
        int floatAt = -1;  // the last position blanked in the floating string: where the symbol goes
        int rawIdx = 0;
        boolean zeroSuppression = true;

        for (int i = 0; i < pic.length(); i++) {
            char c = pic.charAt(i);
            if (floatSuppression && i > floatEnd) {
                // every digit of the floating string was a leading zero: the symbol takes its last position
                cells[floatAt] = floatText;
                floatSuppression = false;
            }
            if (floating != 0 && i >= floatStart && i <= floatEnd) {
                if (i == floatStart) {
                    cells[i] = " ";
                    floatAt = i;
                } else if (c == floating) {
                    char d = raw.charAt(rawIdx++);
                    if (floatSuppression && d == '0' && i < decIdx) {
                        cells[i] = " ";
                        floatAt = i;
                    } else {
                        if (floatSuppression) cells[floatAt] = floatText;
                        floatSuppression = false;
                        zeroSuppression = false;
                        cells[i] = String.valueOf(d);
                    }
                } else if (c == decChar && i == decIdx) {
                    // the decimal point ends the suppression: the symbol goes just left of it (`$.05`)
                    if (floatSuppression) cells[floatAt] = floatText;
                    floatSuppression = false;
                    zeroSuppression = false;
                    cells[i] = String.valueOf(c);
                } else if (floatSuppression) {
                    // an insertion character before the first significant digit is blanked, and floated over
                    cells[i] = " ";
                    floatAt = i;
                } else {
                    cells[i] = c == 'B' ? " " : String.valueOf(c);
                }
                continue;
            }
            if (c == '9' || c == 'Z' || c == '*') {
                char d = raw.charAt(rawIdx++);
                if (c == 'Z') {
                    if (d == '0' && zeroSuppression) cells[i] = " ";
                    else { cells[i] = String.valueOf(d); zeroSuppression = false; }
                } else if (c == '*') {
                    if (d == '0' && zeroSuppression) cells[i] = "*";
                    else { cells[i] = String.valueOf(d); zeroSuppression = false; }
                } else {
                    cells[i] = String.valueOf(d);
                    zeroSuppression = false;
                }
            } else if (c == '.' || c == ',') {
                if (zeroSuppression && (pic.indexOf('Z') != -1 || pic.indexOf('*') != -1)) {
                    if (c == decChar) {
                        cells[i] = String.valueOf(c);
                        zeroSuppression = false; // Decimal point cancels zero suppression
                    } else {
                        cells[i] = pic.indexOf('*') != -1 ? "*" : " ";
                    }
                } else {
                    cells[i] = String.valueOf(c);
                }
            } else if (c == '-') {
                cells[i] = neg ? "-" : " ";
            } else if (c == '+') {
                cells[i] = neg ? "-" : "+";
            } else if (c == 'C' && i + 1 < pic.length() && pic.charAt(i + 1) == 'R') {
                cells[i] = neg ? "CR" : "  ";
                cells[++i] = "";
            } else if (c == 'D' && i + 1 < pic.length() && pic.charAt(i + 1) == 'B') {
                cells[i] = neg ? "DB" : "  ";
                cells[++i] = "";
            } else if (c == '$') {
                cells[i] = cur;
            } else if (c == 'B') {
                // IBM: under cheque protection a suppressed insertion character is an asterisk too
                cells[i] = zeroSuppression && pp.hasStar && i > pp.suppressFrom ? "*" : " ";
            } else if (c == '0' || c == '/') {
                // #12001: suppressed only after a Z or *; `0999`, `/999` and `0ZZ` keep the leading character
                if (zeroSuppression && i > pp.suppressFrom) cells[i] = pp.hasStar ? "*" : " ";
                else cells[i] = String.valueOf(c);
            } else if (c == 'V') {
                cells[i] = ""; // Implicit, no position
                // #12001: the assumed point ends suppression as an actual one does
                if (i == decIdx) zeroSuppression = false;
            } else {
                cells[i] = String.valueOf(c);
            }
        }
        if (floatSuppression) cells[floatAt] = floatText;
        String out = String.join("", cells);
        // IBM: when every digit position is in the floating string, or is Z, a zero value edits to all spaces;
        // when every one is *, to all asterisks but the actual decimal point (#12001)
        if ((allFloating || pp.allSuppressed) && raw.chars().allMatch(ch -> ch == '0')) {
            if (!pp.hasStar) return " ".repeat(out.length());
            for (int i = 0; i < cells.length; i++) {
                if (!(i == decIdx && pic.charAt(i) == decChar)) cells[i] = "*".repeat(cells[i].length());
            }
            return String.join("", cells);
        }
        return out;
    }

    /** {integer digit positions, decimal digit positions} of an edit PICTURE (floating insertion included). */
    // [rule RT-EDIT-PICTURE-SHAPE]
    static int[] shape(String pic) {
        return shape(pic, false);
    }

    /** As shape(pic); `decimalComma` (#4462: DECIMAL-POINT IS COMMA): `,` is the PICTURE's decimal point. */
    static int[] shape(String pic, boolean decimalComma) {
        pic = expand(pic);
        char symbol = '$';
        for (int i = 0; i < pic.length(); i++) {
            if (EDITING.indexOf(pic.charAt(i)) == -1) { symbol = pic.charAt(i); break; }
        }
        pic = pic.replace(symbol, '$');
        int decIdx = pic.indexOf('V');
        if (decIdx == -1) decIdx = pic.indexOf(decimalComma ? ',' : '.');
        if (decIdx == -1) decIdx = pic.length();
        char floating = 0;
        int floatStart = -1, floatEnd = -1;
        for (char f : new char[] {'$', '+', '-'}) {
            int a = pic.indexOf(f);
            if (a == -1) continue;
            int b = a, n = 1;
            for (int i = a + 1; i < pic.length(); i++) {
                char c = pic.charAt(i);
                if (c == f) { b = i; n++; } else if (",.B0/".indexOf(c) == -1) break;
            }
            if (n >= 2) { floating = f; floatStart = a; floatEnd = b; break; }
        }
        int ints = 0, decs = 0;
        for (int i = 0; i < pic.length(); i++) {
            char c = pic.charAt(i);
            boolean floatDigit = floating != 0 && c == floating && i > floatStart && i <= floatEnd;
            if (c == '9' || c == 'Z' || c == '*' || floatDigit) {
                if (i > decIdx) decs++; else ints++;
            }
        }
        return new int[] {ints, decs};
    }

    /** The edited text of a PICTURE (`ZZ9`, `X(3)B99`) with repetition expanded, upper case, S and P kept out. */
    static String expandPic(String pic) { return expand(pic); }

    /** `Z(3)9(2)` -> `ZZZ99`, upper case, without S and P (a sign and scaling have no display position). */
    private static String expand(String pic) {
        StringBuilder ex = new StringBuilder();
        for (int i = 0; i < pic.length(); i++) {
            char c = Character.toUpperCase(pic.charAt(i));
            if (c == '(' && ex.length() > 0) {
                int j = pic.indexOf(')', i);
                int n = Integer.parseInt(pic.substring(i + 1, j).trim());
                char r = ex.charAt(ex.length() - 1);
                for (int k = 1; k < n; k++) ex.append(r);
                i = j;
            } else if (c != 'S' && c != 'P') {
                ex.append(c);
            }
        }
        return ex.toString();
    }
}
