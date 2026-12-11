package __PACKAGE__.cobolrt;

/**
 * A data exception (IBM's S0C7): a typed number was used while the bytes it was decoded from held no number of it
 * (#10822). The Java-like profile decodes a record into typed fields where its bytes are written (READ INTO, a
 * RECEIVE, a group MOVE); a field whose bytes are no number holds null, and only a use of it raises this.
 */
public class CobolDataException extends RuntimeException {
    private static final long serialVersionUID = 1L;

    public CobolDataException(String item) {
        super("data exception (S0C7): " + item + " holds no number");
    }
}
