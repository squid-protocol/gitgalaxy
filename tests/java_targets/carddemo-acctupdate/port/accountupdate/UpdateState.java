package com.gitgalaxy.modernized.accountupdate;

/** What the account update remembers between two turns, after the session: its stage and two sets of details. */
final class UpdateState {

    Stage stage = Stage.NO_ACCOUNT_YET;
    /** The code the stage was read from; it goes back as it came while the stage stays the same. */
    private char code = stage.code();
    private Stage stageOfCode = stage;
    /** The account and customer as they were read. */
    Details shown = Details.BLANK;
    /** The same as the user wants them. */
    Details entered = Details.BLANK;

    static UpdateState parse(String text) {
        UpdateState state = new UpdateState();
        state.code = text.charAt(0);
        state.stage = Stage.of(state.code);
        state.stageOfCode = state.stage;
        state.shown = Details.parse(text.substring(1, 1 + Details.WIDTH));
        state.entered = Details.parse(text.substring(1 + Details.WIDTH));
        return state;
    }

    String format() {
        return (stage == stageOfCode ? code : stage.code()) + shown.format() + entered.format();
    }

    void clear() {
        stage = Stage.NO_ACCOUNT_YET;
        stageOfCode = stage;
        code = stage.code();
        shown = Details.BLANK;
        entered = Details.BLANK;
    }
}
