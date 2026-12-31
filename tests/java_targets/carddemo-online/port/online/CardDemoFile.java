package com.gitgalaxy.modernized.online;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;

import java.util.List;
import java.util.Optional;
import java.util.function.Function;

import org.springframework.data.repository.CrudRepository;

/** One VSAM file of CardDemo over its repository: where the key is, and how a record becomes an entity. */
public final class CardDemoFile<E> {

    private final String name;
    private final CrudRepository<E, ?> repository;
    private final Function<E, byte[]> toRecord;
    private final Function<byte[], E> fromRecord;
    private final Function<byte[], Optional<E>> findById;
    private final String entity;
    private final int keyOffset;
    private final int keyLength;

    /** {@code findById} looks a record up by its key bytes, or is null for a file read through an alternate key. */
    public CardDemoFile(String name, String entity, CrudRepository<E, ?> repository, Function<E, byte[]> toRecord,
            Function<byte[], E> fromRecord, Function<byte[], Optional<E>> findById, int keyOffset, int keyLength) {
        this.name = name;
        this.entity = entity;
        this.repository = repository;
        this.toRecord = toRecord;
        this.fromRecord = fromRecord;
        this.findById = findById;
        this.keyOffset = keyOffset;
        this.keyLength = keyLength;
    }

    String name() {
        return name;
    }

    DetCics.Store<E> store(CicsTask task) {
        if (CicsTask.undefinableFile(name) || task.undefinedInRegion(name)) {
            return DetCics.Store.undefined(OnlineTask.CHARSET);
        }
        DetCics.Store<E> store = new DetCics.Store<>(this::all, toRecord, fromRecord,
                e -> task.write(name, () -> repository.save(e)), e -> task.write(name, () -> repository.delete(e)),
                keyOffset, keyLength, OnlineTask.CHARSET).withLengths(CicsTask.recordLengths(entity));
        return findById == null ? store : store.withFindById(findById::apply);
    }

    private List<E> all() {
        return java.util.stream.StreamSupport.stream(repository.findAll().spliterator(), false).toList();
    }
}
