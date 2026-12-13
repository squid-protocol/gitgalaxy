package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.cobolrt.cics.DetMq;
import com.gitgalaxy.modernized.date.DateInquiry.Completion;
import com.gitgalaxy.modernized.date.DateInquiry.Message;
import com.gitgalaxy.modernized.date.DateInquiry.Opened;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;

import java.nio.ByteBuffer;
import java.nio.charset.Charset;
import java.util.Arrays;

/**
 * CODATE01's MQ calls: the byte layouts of MQOD, MQMD, MQGMO, MQPMO and the trigger message. One message
 * descriptor serves every GET and PUT of the task, so what a GET leaves in it goes out with the next PUT.
 */
final class Codate01Mq {

    private static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final Charset REGION = DetCics.region("IBM037");

    private static final int BUFFER_LENGTH = 1000;
    private static final int TRIGGER_LENGTH = 684;
    private static final int WAIT_MILLIS = 5000;
    /** WAIT + SYNCPOINT + FAIL-IF-QUIESCING + CONVERT. */
    private static final int GET_OPTIONS = 1 + 2 + 8192 + 16384;
    /** SYNCPOINT + DEFAULT-CONTEXT + FAIL-IF-QUIESCING. */
    private static final int PUT_OPTIONS = 2 + 32 + 8192;

    private final CicsTask task;
    private final Storage words = new Storage(32);
    private final Field connection = word(0);
    private final Field handle = word(4);
    private final Field options = word(8);
    private final Field bufferLength = word(12);
    private final Field dataLength = word(16);
    private final Field conditionCode = word(20);
    private final Field reasonCode = word(24);
    private final Storage od = new Storage(168);
    private final Storage md = new Storage(324);
    private final Storage gmo = new Storage(72);
    private final Storage pmo = new Storage(128);
    private final Storage buffer = new Storage(BUFFER_LENGTH);

    Codate01Mq(CicsTask task) {
        this.task = task;
        // MQOD: StrucId, Version, ObjectType = queue, DynamicQName
        text(od, 0, 168, "");
        text(od, 0, 4, "OD");
        number(od, 4, 1);
        number(od, 8, 1);
        text(od, 108, 48, "CSQ.*");
        // MQMD: a datagram, unlimited expiry, default priority and persistence, no ids
        text(md, 0, 324, "");
        text(md, 0, 4, "MD");
        int[] offsets = {4, 8, 12, 16, 20, 24, 28, 40, 44, 96, 272};
        int[] values = {1, 0, 8, -1, 0, 785, 0, -1, 2, 0, 0};
        for (int i = 0; i < offsets.length; i++) {
            number(md, offsets[i], values[i]);
        }
        Arrays.fill(md.bytes, 48, 96, (byte) 0);   // MsgId, CorrelId
        Arrays.fill(md.bytes, 208, 240, (byte) 0); // AccountingToken
        // MQGMO
        text(gmo, 0, 72, "");
        text(gmo, 0, 4, "GMO");
        number(gmo, 4, 1);
        number(gmo, 8, 0);
        number(gmo, 12, 0);
        number(gmo, 16, 0);
        number(gmo, 20, 0);
        // MQPMO: no timeout
        text(pmo, 0, 128, "");
        text(pmo, 0, 4, "PMO");
        number(pmo, 4, 1);
        number(pmo, 8, 0);
        number(pmo, 12, -1);
        for (int at = 16; at <= 28; at += 4) {
            number(pmo, at, 0);
        }
    }

    /** The queue named by the trigger message CICS returned. */
    String triggerQueue(byte[] data) {
        Storage trigger = new Storage(TRIGGER_LENGTH);
        text(trigger, 0, TRIGGER_LENGTH, "");
        DetCics.put(Field.group(trigger, 0, TRIGGER_LENGTH), DetCics.fromRegion(data, REGION, CS));
        return new String(trigger.bytes, 8, 48, CS);
    }

    Opened open(String queue, int openOptions) {
        text(od, 12, 48, queue);
        text(od, 60, 48, "");
        set(options, openOptions);
        DetMq.mqopen(task, connection, group(od), options, handle, conditionCode, reasonCode);
        return new Opened(completion(), get(handle));
    }

    Message get(int queueHandle) {
        Arrays.fill(md.bytes, 48, 96, (byte) 0);
        number(gmo, 8, GET_OPTIONS);
        number(gmo, 12, WAIT_MILLIS);
        set(handle, queueHandle);
        set(bufferLength, BUFFER_LENGTH);
        DetMq.mqget(task, connection, handle, group(md), group(gmo), bufferLength, group(buffer), dataLength,
                conditionCode, reasonCode);
        return new Message(completion(), Arrays.copyOfRange(md.bytes, 48, 72), Arrays.copyOfRange(md.bytes, 72, 96));
    }

    Completion putReply(int queueHandle, String message, byte[] messageId, byte[] correlationId) {
        System.arraycopy(messageId, 0, md.bytes, 48, 24);
        System.arraycopy(correlationId, 0, md.bytes, 72, 24);
        return put(queueHandle, message);
    }

    Completion put(int queueHandle, String message) {
        text(buffer, 0, BUFFER_LENGTH, message);
        text(md, 32, 8, "MQSTR");
        number(md, 28, 0); // the queue manager's character set
        number(pmo, 8, PUT_OPTIONS);
        set(handle, queueHandle);
        set(bufferLength, BUFFER_LENGTH);
        DetMq.mqput(task, connection, handle, group(md), group(pmo), bufferLength, group(buffer), conditionCode,
                reasonCode);
        return completion();
    }

    Completion close(int queueHandle) {
        set(handle, queueHandle);
        set(options, 0);
        DetMq.mqclose(task, connection, handle, options, conditionCode, reasonCode);
        return completion();
    }

    private Completion completion() {
        return new Completion(get(conditionCode), get(reasonCode));
    }

    private Field word(int at) {
        return Field.binary(words, at, 9, 0, true, false);
    }

    private void set(Field word, int value) {
        number(words, word.offset(), value);
    }

    private int get(Field word) {
        return ByteBuffer.wrap(words.bytes).getInt(word.offset());
    }

    private static Field group(Storage storage) {
        return Field.group(storage, 0, storage.bytes.length);
    }

    private static void number(Storage storage, int at, int value) {
        ByteBuffer.wrap(storage.bytes).putInt(at, value);
    }

    /** A fixed-width text field: cut or padded with spaces. */
    private static void text(Storage storage, int at, int length, String value) {
        byte[] bytes = (value + " ".repeat(Math.max(0, length - value.length()))).getBytes(CS);
        System.arraycopy(bytes, 0, storage.bytes, at, length);
    }
}
