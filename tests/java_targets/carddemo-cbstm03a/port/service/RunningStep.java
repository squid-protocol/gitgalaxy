package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.batchjob.Text;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * The job step this program runs in. On z/OS the program finds it in the system's control blocks (PSA, TCB, TIOT). Here
 * whoever starts the step states it, in the property {@code gitgalaxy.mvs.step}: job, step, procedure step and the DD
 * names, each with UCB or NOUCB for whether a device is allocated to it.
 */
record RunningStep(String job, String step, List<Allocation> allocations) {

    record Allocation(String ddName, boolean hasDevice) {
    }

    static RunningStep current() {
        String[] parts = System.getProperty("gitgalaxy.mvs.step", "").split(";", -1);
        if (parts.length != 4) {
            throw new IllegalStateException("gitgalaxy.mvs.step does not state the job step");
        }
        return new RunningStep(parts[0], parts[1], Arrays.stream(parts[3].split(",")).map(RunningStep::allocation).toList());
    }

    private static Allocation allocation(String dd) {
        String[] nameAndDevice = dd.split(":");
        return new Allocation(nameAndDevice[0], "UCB".equals(nameAndDevice[1]));
    }

    /** The lines about the step that open the listing. */
    List<String> listing() {
        List<String> lines = new ArrayList<>();
        lines.add("Running JCL : " + Text.fit(job, 8) + " Step " + Text.fit(step, 8));
        lines.add("DD Names from TIOT: ");
        for (int i = 0; i < allocations.size(); i++) {
            // the program has a second DISPLAY for the last DD, spaced differently
            String noDevice = i == allocations.size() - 1 ? " -- null  UCB" : " --  null UCB";
            Allocation dd = allocations.get(i);
            lines.add(": " + Text.fit(dd.ddName(), 8) + (dd.hasDevice() ? " -- valid UCB" : noDevice));
        }
        return lines;
    }
}
