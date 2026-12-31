package com.gitgalaxy.modernized.online;

import com.gitgalaxy.modernized.dto.screen.ScreenField;
import com.gitgalaxy.modernized.dto.screen.ScreenModel;

import java.util.List;
import java.util.Map;
import java.util.function.Function;

/** One BMS map: its name, its fields, and the class that carries them. */
public record ScreenMap(String map, String mapset, List<ScreenField> fields, Class<? extends ScreenModel> type,
        Function<Map<String, String>, ? extends ScreenModel> model) {

    /** Reads what the user typed into {@code screen} and answers the response code. */
    public int receive(OnlineTask online, Screen screen) {
        return online.receive(screen, map, mapset, fields, type);
    }

    /** Sends the map and goes on whatever the response is. */
    public void trySend(OnlineTask online, Screen screen, String... options) {
        online.trySend(screen, map, mapset, fields, model, options);
    }

    public void send(OnlineTask online, Screen screen, String... options) {
        online.send(screen, map, mapset, fields, model, options);
    }
}
