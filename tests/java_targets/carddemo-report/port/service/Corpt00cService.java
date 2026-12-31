package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.call.CobolRef;
import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.dto.contract.CarddemoCommarea;
import com.gitgalaxy.modernized.dto.screen.Corpt0aScreen;
import com.gitgalaxy.modernized.online.ConversationScreen;
import com.gitgalaxy.modernized.online.Entry;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.OnlineTask;
import com.gitgalaxy.modernized.online.ScreenMap;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.SessionLayout;
import com.gitgalaxy.modernized.online.Text;
import com.gitgalaxy.modernized.reportrequest.EnteredDate;
import com.gitgalaxy.modernized.reportrequest.ReportRequest;

import java.time.LocalDate;
import java.util.List;

import org.springframework.beans.factory.ObjectProvider;
import org.springframework.stereotype.Service;

/** CORPT00C (transaction CR00): the CICS side of the report request. The rules are in {@link ReportRequest}. */
@Service
public class Corpt00cService {

    private static final SessionLayout<CarddemoCommarea> SESSION =
            SessionLayout.of(CarddemoCommarea.class, CarddemoCommarea::new);
    private static final ScreenMap MAP = new ScreenMap(Corpt0aScreen.MAP, Corpt0aScreen.MAPSET, Corpt0aScreen.LAYOUT,
            Corpt0aScreen.class, Corpt0aScreen::fromValues);
    private static final List<String> FIELDS = List.of("MONTHLY", "YEARLY", "CUSTOM", "SDTMM", "SDTDD", "SDTYYYY",
            "EDTMM", "EDTDD", "EDTYYYY", "CONFIRM");
    private static final int JCL_WIDTH = 80;

    private final ObjectProvider<CsutldtcService> dateCheck;
    private final Entry entry = new Entry(ReportRequest.PROGRAM, this::runTask);

    public Corpt00cService(ObjectProvider<CsutldtcService> dateCheck) {
        this.dateCheck = dateCheck;
    }

    public void runTask(CicsTask task) {
        OnlineTask.run(task, SESSION, online -> {
            RequestScreen screen = new RequestScreen(online);
            screen.run(new ReportRequest(screen), new Session());
        });
    }

    private final class RequestScreen extends ConversationScreen implements ReportRequest.Terminal {

        RequestScreen(OnlineTask online) {
            super(online, MAP, ReportRequest.TRANSACTION, ReportRequest.PROGRAM);
        }

        @Override
        public boolean isMonthlyChosen() {
            return isMarked("MONTHLY");
        }

        @Override
        public boolean isYearlyChosen() {
            return isMarked("YEARLY");
        }

        @Override
        public boolean isCustomChosen() {
            return isMarked("CUSTOM");
        }

        private boolean isMarked(String field) {
            return !Text.isEmpty(screen.get(field, 1));
        }

        @Override
        public EnteredDate typedStart() {
            return typedDate("SDT");
        }

        @Override
        public EnteredDate typedEnd() {
            return typedDate("EDT");
        }

        private EnteredDate typedDate(String prefix) {
            return new EnteredDate(screen.get(prefix + "MM", 2), screen.get(prefix + "DD", 2),
                    screen.get(prefix + "YYYY", 4));
        }

        @Override
        public String typedConfirmation() {
            return screen.get("CONFIRM", 1);
        }

        @Override
        public void fillInPeriod(EnteredDate start, EnteredDate end) {
            fillInDate("SDT", start);
            fillInDate("EDT", end);
        }

        private void fillInDate(String prefix, EnteredDate date) {
            screen.set(prefix + "MM", date.month());
            screen.set(prefix + "DD", date.day());
            screen.set(prefix + "YYYY", date.year());
        }

        @Override
        public void clearFields() {
            FIELDS.forEach(field -> screen.set(field, ""));
        }

        @Override
        public LocalDate today() {
            return online.now().toLocalDate();
        }

        /** CSUTLDTC answers severity 0000 for a date; message 2513, a date before October 1582, is accepted too. */
        @Override
        public boolean isDate(String date) {
            CobolRef<String> result = CobolRef.of(" ".repeat(80));
            dateCheck.getObject().handleCall(CobolRef.of(date), CobolRef.of("YYYY-MM-DD"), result);
            String severity = result.get().substring(0, 4);
            String message = result.get().substring(15, 19);
            return severity.equals("0000") || message.equals("2513");
        }

        @Override
        public FileAnswer submit(String line) {
            return online.writeQueue("JOBS", Text.fit(line, JCL_WIDTH));
        }

        @Override
        public void log(String line) {
            online.log(line);
        }
    }

    // ---- entry points for callers that hold the COMMAREA as an object ----

    public Object handleTransaction(String transid, CarddemoCommarea request) {
        return entry.transaction(transid, request);
    }

    public Object handleTransaction(String transid, CarddemoCommarea request, byte[] area) {
        return entry.transaction(transid, request, area);
    }

    public CarddemoCommarea handleLink(CarddemoCommarea request) {
        return entry.link(request);
    }

    public CarddemoCommarea handleLink(CarddemoCommarea request, byte[] area) {
        return entry.link(request, area);
    }

    public byte[] lastAnswerBytes() {
        return entry.lastAnswerBytes();
    }

    public byte[] lastLinkBytes() {
        return entry.lastLinkBytes();
    }
}
