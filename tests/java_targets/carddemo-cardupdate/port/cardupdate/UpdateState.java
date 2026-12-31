package com.gitgalaxy.modernized.cardupdate;

import com.gitgalaxy.modernized.online.Card;

/** What the update remembers from one turn to the next, after the shared part of the session. */
final class UpdateState {

    private static final int RECORD = 1 + 2 * Details.WIDTH;
    private static final int RECORD_USED = 91;
    private static final Details NONE = Details.of("", "");

    Stage stage = Stage.NO_CARD_YET;
    /** The code the session came with, which is not always the stage's own; it stays until the stage changes. */
    private char code = stage.code();
    private Stage stageOfCode = stage;
    /** The card as the file had it when it was shown. */
    Details shown = NONE;
    /** The card as the user wants it. */
    Details entered = NONE;
    /** The record last written. */
    private String written = emptyRecord();

    static UpdateState parse(String text) {
        UpdateState state = new UpdateState();
        state.code = text.charAt(0);
        state.stage = Stage.of(state.code);
        state.stageOfCode = state.stage;
        state.shown = Details.parse(text.substring(1, 1 + Details.WIDTH));
        state.entered = Details.parse(text.substring(1 + Details.WIDTH, RECORD));
        state.written = text.substring(RECORD);
        return state;
    }

    String format() {
        return (stage == stageOfCode ? code : stage.code()) + shown.format() + entered.format() + written;
    }

    void clear() {
        stage = Stage.NO_CARD_YET;
        stageOfCode = stage;
        code = stage.code();
        shown = NONE;
        entered = NONE;
        write(emptyRecord());
    }

    void write(Card card) {
        write(card.format());
    }

    /** The end of the record is not a field of the card: it keeps what it held. */
    private void write(String record) {
        written = record.substring(0, RECORD_USED) + written.substring(RECORD_USED);
    }

    private static String emptyRecord() {
        return new Card("", "0".repeat(11), "000", "", "", "").format();
    }
}
