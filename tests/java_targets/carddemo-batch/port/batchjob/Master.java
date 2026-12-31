package com.gitgalaxy.modernized.batchjob;

import com.gitgalaxy.modernized.batch.CobolFiles;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.batch.DetFiles;

import java.util.Optional;
import java.util.function.Consumer;
import java.util.function.Function;
import java.util.function.Supplier;

/** Where a keyed file's records live: its repository, its record length, and its key at the start of the record. */
public record Master<E>(int length, int keyLength, Supplier<? extends Iterable<E>> all, Function<E, byte[]> toRecord,
        Function<byte[], E> fromRecord, Consumer<E> save, Function<String, Optional<E>> findByKey) {

    DetFiles.Indexed<E> file(CobolFiles files, String dd, Storage area) {
        return new DetFiles.Indexed<E>(files, dd, area, 0, length, 0, keyLength,
                () -> java.util.stream.StreamSupport.stream(all.get().spliterator(), false).toList(),
                toRecord, fromRecord, save::accept, BatchStep.CHARSET)
                .withFindById(record -> findByKey.apply(new String(record, 0, keyLength, BatchStep.CHARSET)));
    }
}
