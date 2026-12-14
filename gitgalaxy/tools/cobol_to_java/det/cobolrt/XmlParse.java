package __PACKAGE__.cobolrt;

import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.ArrayDeque;
import java.util.Deque;

/**
 * XML PARSE (Enterprise COBOL 6.4 Language Reference, "XML PARSE statement", "XML special registers", "XML events").
 * Modelled from IBM's definition alone: the oracle (GnuCOBOL 3.1.2) has no XML PARSE statement here to prove it
 * against, so a port using it is oracle-unbacked (register X83, queued for z/OS calibration on #6492).
 *
 * <p>Drives the COBOL PROCESSING PROCEDURE ({@link Runnable}) for each IBM XML event in document order, populating
 * {@code XML-EVENT} (30-byte alphanumeric), {@code XML-TEXT} (alphanumeric, up to the buffer length), and
 * {@code XML-CODE} (S9(9) BINARY). Handles well-formed XML 1.0 elements, attributes, text content, entity references
 * ({@code &amp;}, {@code &lt;}, {@code &gt;}, {@code &quot;}, {@code &apos;}), comments, XML declarations, and empty
 * elements ({@code <tag/>}). CDATA, DOCTYPE/DTD, namespaces, and non-ASCII text raise a {@link Hole}; malformed XML
 * delivers an {@code EXCEPTION} event (XML-CODE 100).
 */
public final class XmlParse {
    /** IBM XML-CODE for a malformed XML document exception (generic parse error; queued for z/OS calibration #6492). */
    public static final int CODE_MALFORMED = 100;

    private XmlParse() {
    }

    /**
     * Parses {@code src} and invokes {@code handler} for each XML event. Throws {@link Hole} on a parse exception
     * (when the COBOL statement has no ON EXCEPTION / NOT ON EXCEPTION and does not read XML-CODE).
     */
    // [rule RT-CBL-XML-PARSE]
    public static int parse(Field src, Field eventField, Field textField, Field codeField, Charset cs, Runnable handler) {
        int code = tryParse(src, eventField, textField, codeField, cs, handler);
        if (code != 0) {
            throw new Hole("XML PARSE: exception condition (XML-CODE " + code
                    + "), modelled only with ON EXCEPTION / NOT ON EXCEPTION or XML-CODE");
        }
        return code;
    }

    /**
     * Parses {@code src} and invokes {@code handler} for each XML event, returning the final {@code XML-CODE}
     * ({@code 0} on success, {@code -1} if the handler terminated parsing, or {@link #CODE_MALFORMED} on malformed XML).
     */
    // [rule RT-CBL-XML-PARSE]
    public static int tryParse(Field src, Field eventField, Field textField, Field codeField, Charset cs, Runnable handler) {
        String raw = Cobol.text(src, cs);
        int end = raw.length();
        while (end > 0 && raw.charAt(end - 1) == ' ') {
            end--;
        }
        String doc = raw.substring(0, end);
        for (int i = 0; i < doc.length(); i++) {
            if (doc.charAt(i) > 0x7F) {
                throw new Hole("XML PARSE: non-ASCII character U+" + Integer.toHexString(doc.charAt(i)).toUpperCase()
                        + " is not modelled (ASCII subset only)");
            }
        }
        Parser p = new Parser(doc, eventField, textField, codeField, cs, handler);
        return p.run();
    }

    private static final class StopParse extends RuntimeException {
        final int code;

        StopParse(int code) {
            this.code = code;
        }
    }

    private static final class XmlError extends RuntimeException {
        final int code;
        final String fragment;

        XmlError(String msg, int code, String fragment) {
            super(msg);
            this.code = code;
            this.fragment = fragment;
        }
    }

    private static final class Parser {
        final String s;
        final int len;
        final Field eventField;
        final Field textField;
        final Field codeField;
        final Charset cs;
        final Runnable handler;
        final Deque<String> stack = new ArrayDeque<>();
        int pos;

        Parser(String s, Field eventField, Field textField, Field codeField, Charset cs, Runnable handler) {
            this.s = s;
            this.len = s.length();
            this.eventField = eventField;
            this.textField = textField;
            this.codeField = codeField;
            this.cs = cs;
            this.handler = handler;
        }

        int run() {
            try {
                emit("START-OF-DOCUMENT", s, 0);
                skipWs();
                if (pos >= len) {
                    throw new XmlError("empty XML document", CODE_MALFORMED, "");
                }
                if (startsWith("<?xml")) {
                    parseXmlDecl();
                    skipWs();
                }
                while (pos < len) {
                    if (startsWith("<!--")) {
                        parseComment();
                        skipWs();
                    } else if (startsWith("<!DOCTYPE") || startsWith("<![CDATA[")) {
                        throw new Hole("XML PARSE: DOCTYPE / CDATA is not modelled");
                    } else if (startsWith("<?")) {
                        parsePI();
                        skipWs();
                    } else {
                        break;
                    }
                }
                if (pos >= len || s.charAt(pos) != '<') {
                    throw new XmlError("expected root element", CODE_MALFORMED, tail());
                }
                parseElement();
                while (pos < len) {
                    skipWs();
                    if (pos >= len) {
                        break;
                    }
                    if (startsWith("<!--")) {
                        parseComment();
                    } else if (startsWith("<?")) {
                        parsePI();
                    } else {
                        throw new XmlError("trailing content after root element", CODE_MALFORMED, tail());
                    }
                }
                emit("END-OF-DOCUMENT", "", 0);
                return 0;
            } catch (StopParse sp) {
                return sp.code;
            } catch (XmlError err) {
                setFields("EXCEPTION", err.fragment, err.code);
                handler.run();
                return codeField != null ? Cobol.num(codeField, cs).intValue() : err.code;
            }
        }

        private void parseXmlDecl() {
            int close = s.indexOf("?>", pos + 5);
            if (close < 0) {
                throw new XmlError("unterminated XML declaration", CODE_MALFORMED, tail());
            }
            String body = s.substring(pos + 5, close);
            pos = close + 2;
            String ver = extractPseudoAttr(body, "version");
            if (ver != null) {
                emit("VERSION-INFORMATION", ver, 0);
            }
            String enc = extractPseudoAttr(body, "encoding");
            if (enc != null) {
                emit("ENCODING-DECLARATION", enc, 0);
            }
            String sa = extractPseudoAttr(body, "standalone");
            if (sa != null) {
                emit("STANDALONE-DECLARATION", sa, 0);
            }
        }

        private String extractPseudoAttr(String body, String attr) {
            int idx = body.indexOf(attr);
            if (idx < 0) {
                return null;
            }
            int eq = body.indexOf('=', idx + attr.length());
            if (eq < 0) {
                return null;
            }
            int q = eq + 1;
            while (q < body.length() && isWs(body.charAt(q))) {
                q++;
            }
            if (q >= body.length() || (body.charAt(q) != '"' && body.charAt(q) != '\'')) {
                return null;
            }
            char quote = body.charAt(q);
            int end = body.indexOf(quote, q + 1);
            return end < 0 ? null : body.substring(q + 1, end);
        }

        private void parseComment() {
            int close = s.indexOf("-->", pos + 4);
            if (close < 0) {
                throw new XmlError("unterminated comment", CODE_MALFORMED, tail());
            }
            String text = s.substring(pos + 4, close);
            pos = close + 3;
            emit("COMMENT", text, 0);
        }

        private void parsePI() {
            int close = s.indexOf("?>", pos + 2);
            if (close < 0) {
                throw new XmlError("unterminated processing instruction", CODE_MALFORMED, tail());
            }
            String inner = s.substring(pos + 2, close);
            pos = close + 2;
            int sp = 0;
            while (sp < inner.length() && !isWs(inner.charAt(sp))) {
                sp++;
            }
            emit("PROCESSING-INSTRUCTION-TARGET", inner.substring(0, sp), 0);
            String data = sp < inner.length() ? inner.substring(sp).trim() : "";
            if (!data.isEmpty()) {
                emit("PROCESSING-INSTRUCTION-DATA", data, 0);
            }
        }

        private void parseElement() {
            pos++; // consume '<'
            String tag = readName();
            if (tag.isEmpty()) {
                throw new XmlError("empty element name", CODE_MALFORMED, tail());
            }
            if (tag.indexOf(':') >= 0) {
                throw new Hole("XML PARSE: XML namespaces (" + tag + ") are not modelled");
            }
            stack.push(tag);
            emit("START-OF-ELEMENT", tag, 0);
            while (true) {
                skipWs();
                if (pos >= len) {
                    throw new XmlError("unterminated start tag <" + tag, CODE_MALFORMED, tail());
                }
                if (startsWith("/>")) {
                    pos += 2;
                    stack.pop();
                    emit("END-OF-ELEMENT", tag, 0);
                    return;
                }
                if (s.charAt(pos) == '>') {
                    pos++;
                    break;
                }
                String attr = readName();
                if (attr.isEmpty()) {
                    throw new XmlError("invalid attribute name in <" + tag + ">", CODE_MALFORMED, tail());
                }
                if (attr.indexOf(':') >= 0) {
                    throw new Hole("XML PARSE: XML namespaces (" + attr + ") are not modelled");
                }
                skipWs();
                if (pos >= len || s.charAt(pos) != '=') {
                    throw new XmlError("expected '=' after attribute " + attr, CODE_MALFORMED, tail());
                }
                pos++;
                skipWs();
                if (pos >= len || (s.charAt(pos) != '"' && s.charAt(pos) != '\'')) {
                    throw new XmlError("expected quoted attribute value for " + attr, CODE_MALFORMED, tail());
                }
                char quote = s.charAt(pos++);
                int vStart = pos;
                int vEnd = s.indexOf(quote, vStart);
                if (vEnd < 0) {
                    throw new XmlError("unterminated attribute value for " + attr, CODE_MALFORMED, tail());
                }
                String val = unescape(s.substring(vStart, vEnd));
                pos = vEnd + 1;
                emit("ATTRIBUTE-NAME", attr, 0);
                emit("ATTRIBUTE-CHARACTERS", val, 0);
            }
            // Parse children until </tag>
            while (pos < len) {
                if (startsWith("</")) {
                    pos += 2;
                    String closeTag = readName();
                    skipWs();
                    if (pos >= len || s.charAt(pos) != '>') {
                        throw new XmlError("unterminated end tag </" + closeTag, CODE_MALFORMED, tail());
                    }
                    pos++;
                    String expected = stack.pop();
                    if (!expected.equals(closeTag)) {
                        throw new XmlError("mismatched end tag </" + closeTag + "> for <" + expected + ">",
                                CODE_MALFORMED, closeTag);
                    }
                    emit("END-OF-ELEMENT", closeTag, 0);
                    return;
                }
                if (startsWith("<!--")) {
                    parseComment();
                } else if (startsWith("<![CDATA[") || startsWith("<!DOCTYPE")) {
                    throw new Hole("XML PARSE: DOCTYPE / CDATA is not modelled");
                } else if (startsWith("<?")) {
                    parsePI();
                } else if (s.charAt(pos) == '<') {
                    parseElement();
                } else {
                    int next = s.indexOf('<', pos);
                    if (next < 0) {
                        throw new XmlError("unclosed element <" + tag + ">", CODE_MALFORMED, tail());
                    }
                    String text = unescape(s.substring(pos, next));
                    pos = next;
                    if (!text.isEmpty()) {
                        emit("CONTENT-CHARACTERS", text, 0);
                    }
                }
            }
            throw new XmlError("unclosed element <" + tag + ">", CODE_MALFORMED, tail());
        }

        private String readName() {
            int start = pos;
            while (pos < len) {
                char c = s.charAt(pos);
                if (Character.isLetterOrDigit(c) || c == '-' || c == '_' || c == '.' || c == ':') {
                    pos++;
                } else {
                    break;
                }
            }
            return s.substring(start, pos);
        }

        private String unescape(String text) {
            if (text.indexOf('&') < 0) {
                return text;
            }
            StringBuilder out = new StringBuilder(text.length());
            int i = 0;
            while (i < text.length()) {
                char c = text.charAt(i);
                if (c != '&') {
                    out.append(c);
                    i++;
                    continue;
                }
                int semi = text.indexOf(';', i + 1);
                if (semi < 0) {
                    throw new XmlError("unterminated entity reference", CODE_MALFORMED, text.substring(i));
                }
                String ent = text.substring(i + 1, semi);
                switch (ent) {
                    case "amp" -> out.append('&');
                    case "lt" -> out.append('<');
                    case "gt" -> out.append('>');
                    case "quot" -> out.append('"');
                    case "apos" -> out.append('\'');
                    default -> {
                        if (ent.startsWith("#")) {
                            int cp = ent.startsWith("#x") || ent.startsWith("#X")
                                    ? Integer.parseInt(ent.substring(2), 16)
                                    : Integer.parseInt(ent.substring(1), 10);
                            if (cp > 0x7F) {
                                throw new Hole("XML PARSE: non-ASCII character reference &" + ent + "; is not modelled");
                            }
                            out.append((char) cp);
                        } else {
                            throw new Hole("XML PARSE: custom entity &" + ent + "; is not modelled");
                        }
                    }
                }
                i = semi + 1;
            }
            return out.toString();
        }

        private void emit(String eventName, String text, int code) {
            setFields(eventName, text, code);
            handler.run();
            if (codeField != null && Cobol.num(codeField, cs).intValue() == -1) {
                throw new StopParse(-1);
            }
        }

        private void setFields(String eventName, String text, int code) {
            if (eventField != null) {
                storePadded(eventField, eventName);
            }
            if (textField != null) {
                if (text.length() > textField.length()) {
                    throw new Hole("XML PARSE: event text of " + text.length()
                            + " bytes exceeds XML-TEXT buffer of " + textField.length() + " bytes");
                }
                storePadded(textField, text);
            }
            if (codeField != null) {
                Cobol.store(codeField, BigDecimal.valueOf(code), false, cs);
            }
        }

        private void storePadded(Field f, String v) {
            byte[] srcBytes = v.getBytes(cs);
            byte[] buf = new byte[f.length()];
            byte space = " ".getBytes(cs)[0];
            int n = Math.min(srcBytes.length, buf.length);
            System.arraycopy(srcBytes, 0, buf, 0, n);
            for (int i = n; i < buf.length; i++) {
                buf[i] = space;
            }
            f.putRaw(buf);
        }

        private boolean startsWith(String prefix) {
            return s.regionMatches(pos, prefix, 0, prefix.length());
        }

        private void skipWs() {
            while (pos < len && isWs(s.charAt(pos))) {
                pos++;
            }
        }

        private static boolean isWs(char c) {
            return c == ' ' || c == '\t' || c == '\r' || c == '\n';
        }

        private String tail() {
            return s.substring(pos, Math.min(len, pos + 40));
        }
    }
}
