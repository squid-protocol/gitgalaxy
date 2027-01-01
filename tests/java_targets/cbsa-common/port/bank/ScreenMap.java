package com.gitgalaxy.modernized.bank;

import com.gitgalaxy.modernized.dto.screen.ScreenField;
import com.gitgalaxy.modernized.dto.screen.ScreenModel;

import java.util.List;
import java.util.Map;
import java.util.function.Function;

/** One BMS map: its name, its fields, and the class that carries them. */
public record ScreenMap(String map, String mapset, List<ScreenField> fields, Class<? extends ScreenModel> type,
        Function<Map<String, String>, ? extends ScreenModel> model) {
}
