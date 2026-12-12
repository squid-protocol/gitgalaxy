package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.batch.Sysout;
import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.date.DateInquiry;

import org.springframework.stereotype.Service;

/** CODATE01 (transaction CDRD): the CICS side of the date inquiry. The rules are in {@link DateInquiry}. */
@Service
public class Codate01Service {

    private static final int TRIGGER_LENGTH = 684;

    private byte[] lastAnswerBytes;

    /** The task has ended inside a command: a RETURN, or an abend. */
    private static final class TaskEnded extends RuntimeException {
        TaskEnded() {
            super(null, null, false, false);
        }
    }

    public void runTask(CicsTask task) {
        try {
            new DateInquiry(new TaskRegion(task)).run();
        } catch (TaskEnded ended) {
            // nothing left to do
        }
        if (!task.ended()) {
            task.returnTransid(null, null);
        }
    }

    public void handleTransaction(String transid) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.transaction(transid, null);
        region.run(task, "CODATE01", this::runTask);
    }

    public void handleTransaction(String transid, byte[] area) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.transaction(transid, null, area);
        region.run(task, "CODATE01", this::runTask);
        lastAnswerBytes = task.returnedBytes();
    }

    /** @facade-helper the bytes the last task answered with */
    public byte[] lastAnswerBytes() {
        return DetCics.copyBytes(lastAnswerBytes);
    }

    private static final class TaskRegion implements DateInquiry.Region {

        private final CicsTask task;
        private final Codate01Mq mq;

        TaskRegion(CicsTask task) {
            this.task = task;
            this.mq = new Codate01Mq(task);
        }

        @Override
        public DateInquiry.Trigger retrieve() {
            CicsTask.RetrieveResult result = task.retrieve(TRIGGER_LENGTH, false, false, false);
            String queue = result.data() == null ? "" : mq.triggerQueue(result.data());
            return new DateInquiry.Trigger(DetCics.resp(result.resp()), queue);
        }

        @Override
        public DateInquiry.Opened open(String queue, int options) {
            return mq.open(queue, options);
        }

        @Override
        public DateInquiry.Message get(int handle) {
            return mq.get(handle);
        }

        @Override
        public DateInquiry.Completion putReply(int handle, String text, byte[] messageId, byte[] correlationId) {
            return mq.putReply(handle, text, messageId, correlationId);
        }

        @Override
        public DateInquiry.Completion putError(int handle, String text) {
            return mq.put(handle, text);
        }

        @Override
        public DateInquiry.Completion close(int handle) {
            return mq.close(handle);
        }

        @Override
        public void syncpoint() {
            int[] planned = task.planned("SYNCPOINT", "-");
            if (planned[0] == 0) {
                task.syncpoint();
            } else {
                // no RESP and no HANDLE: CICS abends the task
                task.abendOnCondition(DetCics.condition(planned[0]));
                throw new TaskEnded();
            }
        }

        @Override
        public DateInquiry.Clock now() {
            long time = task.asktime();
            return new DateInquiry.Clock(CicsTask.formatDate(time, "MMDDYYYY", "-"), CicsTask.formatTime(time, ":"));
        }

        @Override
        public void display(String line) {
            Sysout.display(line);
        }

        @Override
        public void returnToCics() {
            task.returnTransid(null, null);
            throw new TaskEnded();
        }
    }
}
