package __PACKAGE__.cobolrt;

import java.math.BigDecimal;
import java.math.MathContext;
import java.math.RoundingMode;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.util.List;

/**
 * XML GENERATE (Enterprise COBOL 6.4 Language Reference, "XML GENERATE statement" and its Operation, Format
 * conversion, Trimming, and XML element/attribute name formation pages). Modelled from IBM's definition alone: the
 * oracle (GnuCOBOL 3.1.2) has no XML GENERATE statement here to prove it against, so a port using it is
 * oracle-unbacked (register X82, queued for z/OS calibration on #6492).
 *
 * <p>The translator hands over the tree of the source group: its non-ignored elementary items under their group names,
 * with optional {@link #attribute(Node)} and {@link #content(Node)} wrappers for WITH ATTRIBUTES / TYPE OF. The text
 * is written to the receiver as 7-bit ASCII bytes; only the bytes generated change, the rest of the receiver keeps
 * what it held. Overflow sets XML-CODE 400 (or throws {@link Hole} when no exception phrase or XML-CODE is present).
 */
public final class XmlGenerate {
    /** IBM Enterprise COBOL 6.4 Programming Guide, "XML GENERATE exceptions": receiver too small. */
    public static final int CODE_TOO_SMALL = 400;
    private static final String XML_DECL = "<?xml version=\"1.0\" encoding=\"UTF-8\"?>";

    private XmlGenerate() {
    }

    /** One XML item: an element, attribute, text content, or repeated table of elements. */
    public abstract static class Node {
        final String name;

        Node(String name) {
            this.name = name;
        }

        /** Render this node as an XML element (or repeated elements for a table). */
        abstract void render(StringBuilder out, Charset cs);

        /** Render the raw text value of an elementary item (for attributes and CONTENT). */
        String textValue(Charset cs) {
            throw new Hole("XML GENERATE: " + name + " is not an elementary item");
        }

        boolean isAttribute() {
            return false;
        }

        /** True when SUPPRESS ... WHEN leaves this node out. */
        boolean skip(Charset cs) {
            return false;
        }
    }

    /** A group element: {@code <name attr="v">children</name>}. */
    public static Node group(String name, Node... members) {
        return new Group(name, List.of(members));
    }

    /** A fixed OCCURS table: repeats its elements in order (0 elements -> nothing written). */
    public static Node array(String name, Node... elements) {
        return new Array(name, List.of(elements));
    }

    /**
     * An OCCURS ... DEPENDING ON table: renders the first {@code count} elements. A count outside {@code low} to the
     * maximum is undefined by IBM: a {@link Hole}.
     */
    public static Node table(String name, int count, int low, String depending, Node... elements) {
        if (count < low || count > elements.length) {
            throw new Hole("XML GENERATE: " + depending + " holds " + count + ", outside " + low + " to "
                    + elements.length + " of the table " + name + "; IBM leaves it undefined");
        }
        return new Array(name, List.of(elements).subList(0, count));
    }

    /** An alphanumeric / alphabetic elementary item: trailing spaces trimmed, one space if all spaces. */
    public static Node text(String name, Field f, String... when) {
        return new Text(name, f, when);
    }

    /** A fixed-point or COMP-1 numeric elementary item: edited per IBM's XML GENERATE rules. */
    public static Node number(String name, Field f, String... when) {
        return new Number(name, f, when);
    }

    /** Marks an elementary item as an XML attribute on its enclosing group element (WITH ATTRIBUTES / TYPE IS ATTRIBUTE). */
    public static Node attribute(Node inner) {
        return new Wrapped(inner, true, false);
    }

    /** Marks an elementary item as untagged character content of its enclosing group element (TYPE IS CONTENT). */
    public static Node content(Node inner) {
        return new Wrapped(inner, false, true);
    }

    /**
     * Writes the XML document for {@code root} into {@code into} and returns the byte count (COUNT IN). Throws
     * {@link Hole} if the receiver is too small (when the COBOL statement has no ON EXCEPTION and no XML-CODE).
     */
    // [rule RT-CBL-XML-GENERATE]
    public static int generate(Field into, Node root, Charset cs, boolean xmlDecl) {
        int n = tryGenerate(into, root, cs, xmlDecl);
        if (n < 0) {
            throw new Hole("XML GENERATE: the XML is longer than the receiver of " + into.length()
                    + " bytes; IBM raises the exception condition (XML-CODE " + CODE_TOO_SMALL
                    + "), which is modelled only with ON EXCEPTION / NOT ON EXCEPTION or XML-CODE");
        }
        return n;
    }

    /**
     * As {@link #generate}, returning {@code -1} instead of throwing when the receiver is too small (the caller sets
     * XML-CODE 400 and runs ON EXCEPTION if present; receiver bytes are left untouched on overflow).
     */
    // [rule RT-CBL-XML-GENERATE]
    public static int tryGenerate(Field into, Node root, Charset cs, boolean xmlDecl) {
        StringBuilder sb = new StringBuilder();
        if (xmlDecl) {
            sb.append(XML_DECL);
        }
        root.render(sb, cs);
        byte[] bytes = sb.toString().getBytes(StandardCharsets.US_ASCII);
        if (bytes.length > into.length()) {
            return -1;
        }
        into.putRaw(bytes);
        return bytes.length;
    }

    private static boolean allBytes(byte[] raw, String w, Charset cs) {
        byte b = switch (w) {
            case "SPACE" -> " ".getBytes(cs)[0];
            case "LOW-VALUE" -> (byte) 0x00;
            default -> (byte) 0xFF;
        };
        for (byte x : raw) {
            if (x != b) {
                return false;
            }
        }
        return true;
    }

    private static final class Wrapped extends Node {
        final Node inner;
        final boolean attr;
        final boolean cont;

        Wrapped(Node inner, boolean attr, boolean cont) {
            super(inner.name);
            this.inner = inner;
            this.attr = attr;
            this.cont = cont;
        }

        @Override
        boolean isAttribute() {
            return attr;
        }

        @Override
        boolean skip(Charset cs) {
            return inner.skip(cs);
        }

        @Override
        String textValue(Charset cs) {
            return inner.textValue(cs);
        }

        @Override
        void render(StringBuilder out, Charset cs) {
            if (cont) {
                escape(out, inner.textValue(cs));
            } else {
                inner.render(out, cs);
            }
        }
    }

    private static final class Array extends Node {
        final List<Node> elements;

        Array(String name, List<Node> elements) {
            super(name);
            this.elements = elements;
        }

        @Override
        boolean skip(Charset cs) {
            for (Node e : elements) {
                if (!e.skip(cs)) {
                    return false;
                }
            }
            return true;
        }

        @Override
        void render(StringBuilder out, Charset cs) {
            for (Node e : elements) {
                if (!e.skip(cs)) {
                    e.render(out, cs);
                }
            }
        }
    }

    private static final class Group extends Node {
        final List<Node> members;

        Group(String name, List<Node> members) {
            super(name);
            this.members = members;
        }

        @Override
        boolean skip(Charset cs) {
            for (Node m : members) {
                if (!m.skip(cs)) {
                    return false;
                }
            }
            return true;
        }

        @Override
        void render(StringBuilder out, Charset cs) {
            out.append('<').append(name);
            for (Node m : members) {
                if (m.isAttribute() && !m.skip(cs)) {
                    out.append(' ').append(m.name).append("=\"");
                    escape(out, m.textValue(cs));
                    out.append('"');
                }
            }
            out.append('>');
            for (Node m : members) {
                if (!m.isAttribute() && !m.skip(cs)) {
                    m.render(out, cs);
                }
            }
            out.append("</").append(name).append('>');
        }
    }

    private static final class Text extends Node {
        final Field f;
        final String[] when;

        Text(String name, Field f, String[] when) {
            super(name);
            this.f = f;
            this.when = when;
        }

        @Override
        boolean skip(Charset cs) {
            for (String w : when) {
                if (w.equals("ZERO") ? Cobol.text(f, cs).chars().allMatch(c -> c == '0') : allBytes(f.raw(), w, cs)) {
                    return true;
                }
            }
            return false;
        }

        @Override
        String textValue(Charset cs) {
            String raw = Cobol.text(f, cs);
            int end = raw.length();
            while (end > 0 && raw.charAt(end - 1) == ' ') {
                end--;
            }
            return end == 0 ? " " : raw.substring(0, end);
        }

        @Override
        void render(StringBuilder out, Charset cs) {
            out.append('<').append(name).append('>');
            escape(out, textValue(cs));
            out.append("</").append(name).append('>');
        }
    }

    private static final class Number extends Node {
        final Field f;
        final String[] when;

        Number(String name, Field f, String[] when) {
            super(name);
            this.f = f;
            this.when = when;
        }

        @Override
        boolean skip(Charset cs) {
            for (String w : when) {
                if (w.equals("ZERO")) {
                    if (read(cs).signum() == 0) {
                        return true;
                    }
                } else if (allBytes(f.raw(), w, cs)) {
                    return true;
                }
            }
            return false;
        }

        private BigDecimal read(Charset cs) {
            byte[] raw = f.raw();
            boolean negZero;
            if (f.kind() == Field.Kind.NUMERIC_DISPLAY) {
                for (int i = 0; i < raw.length; i++) {
                    boolean digit = raw[i] >= '0' && raw[i] <= '9';
                    boolean punch = f.isSigned() && i == raw.length - 1
                            && "{ABCDEFGHI}JKLMNOPQR".indexOf((char) raw[i]) >= 0;
                    if (!digit && !punch) {
                        throw invalid();
                    }
                }
                negZero = f.isSigned() && "}JKLMNOPQR".indexOf((char) raw[raw.length - 1]) >= 0;
            } else if (f.kind() == Field.Kind.NUMERIC_PACKED) {
                for (int i = 0; i < raw.length; i++) {
                    int hi = (raw[i] >> 4) & 0x0F;
                    int lo = raw[i] & 0x0F;
                    boolean last = i == raw.length - 1;
                    if (hi > 9 || (last ? lo < 0x0A : lo > 9)) {
                        throw invalid();
                    }
                }
                int sign = raw[raw.length - 1] & 0x0F;
                negZero = f.isSigned() && (sign == 0x0B || sign == 0x0D);
            } else if (f.kind() == Field.Kind.NUMERIC_BINARY) {
                negZero = false;
            } else if (f.kind() == Field.Kind.NUMERIC_FLOAT) {
                if (f.len != 4) {
                    throw new Hole("XML GENERATE: " + name + " is a COMP-2; IBM's conversion picture for it is illegal");
                }
                return Hfp.read(f);
            } else {
                throw new Hole("XML GENERATE: " + name + " is not a DISPLAY, packed or binary number");
            }
            BigDecimal v = Cobol.num(f, cs);
            if (f.kind() == Field.Kind.NUMERIC_BINARY && !f.nativeBin
                    && v.abs().compareTo(BigDecimal.TEN.pow(f.digits() - f.scale())) >= 0) {
                throw new Hole("XML GENERATE: binary item " + name + " holds a value past its PICTURE's digits; "
                        + "IBM's text for it depends on the TRUNC option and is not modelled");
            }
            if (v.signum() == 0 && negZero) {
                throw new Hole("XML GENERATE: a negative zero in " + name + " is not modelled");
            }
            return v;
        }

        private String floatText(BigDecimal v) {
            if (v.signum() == 0) {
                throw new Hole("XML GENERATE: " + name + " holds zero; IBM's trimming of the float picture is not stated");
            }
            BigDecimal r = v.abs().round(new MathContext(9, RoundingMode.HALF_UP));
            int exp = r.precision() - r.scale() - 1;
            String d = r.unscaledValue().toString();
            d = d + "0".repeat(9 - d.length());
            String e = String.valueOf(Math.abs(exp));
            return (v.signum() < 0 ? "-" : "") + d.charAt(0) + "." + d.substring(1) + "E" + (exp < 0 ? "-" : "+")
                    + (e.length() < 2 ? "0" : "") + e;
        }

        private Hole invalid() {
            return new Hole("XML GENERATE: non-digit data in numeric item " + name
                    + "; IBM documents no result (undefined by IBM, register C11)");
        }

        @Override
        String textValue(Charset cs) {
            BigDecimal v = read(cs);
            if (f.kind() == Field.Kind.NUMERIC_FLOAT) {
                return floatText(v);
            }
            if (v.signum() == 0) {
                return f.scale() > 0 ? "0." + "0".repeat(f.scale()) : "0";
            }
            return v.toPlainString();
        }

        @Override
        void render(StringBuilder out, Charset cs) {
            out.append('<').append(name).append('>');
            out.append(textValue(cs));
            out.append("</").append(name).append('>');
        }
    }

    private static void escape(StringBuilder out, String s) {
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c > 0x7F) {
                throw new Hole("XML GENERATE: non-ASCII character U+" + Integer.toHexString(c).toUpperCase()
                        + " is not modelled (ASCII subset only)");
            }
            if (c < 0x20 && c != '\t' && c != '\n' && c != '\r') {
                throw new Hole("XML GENERATE: XML 1.0 illegal control character 0x"
                        + Integer.toHexString(c).toUpperCase());
            }
            switch (c) {
                case '&' -> out.append("&amp;");
                case '<' -> out.append("&lt;");
                case '>' -> out.append("&gt;");
                case '"' -> out.append("&quot;");
                case '\'' -> out.append("&apos;");
                default -> out.append(c);
            }
        }
    }
}
