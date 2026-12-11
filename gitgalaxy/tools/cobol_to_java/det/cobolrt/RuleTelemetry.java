package __PACKAGE__.cobolrt;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import java.util.TreeMap;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.LongAdder;

/**
 * Optional, low-overhead runtime rule/quirk telemetry (#4713, #4716).
 *
 * <p>Off by default ({@link #isEnabled()} is {@code false} unless {@code -Dcobolrt.telemetry=true} is set): when off,
 * {@link #hit(String)} is a single volatile read and returns immediately with zero allocations. When enabled, records
 * execution counts keyed by {@code cobolrt_rules.json} rule IDs so evidence reports (#4713) can list exercised rules
 * and exit-route reports (#4716) can identify COBOL quirks that never fired. If {@code -Dcobolrt.telemetry.dump=PATH}
 * is also set, the JSON snapshot is written to {@code PATH} on JVM shutdown.
 *
 * <p>#10821: with {@code -Dcobolrt.telemetry.sites.dump=PATH} each hit is also counted against the call site that
 * caused it, the first stack frame outside the runtime ({@code File.java:line} of the port), and
 * {@code {"File.java:line": {ruleId: count}}} is written to {@code PATH} on shutdown. The exit-route report then
 * judges a cobolrt call by what fired at that call, not anywhere in the program. It walks the stack on every hit, so
 * it is for evidence runs only; the per-rule dump above is unchanged.
 */
public final class RuleTelemetry {
    private static volatile boolean enabled = Boolean.getBoolean("cobolrt.telemetry");
    private static final ConcurrentHashMap<String, LongAdder> COUNTS = new ConcurrentHashMap<>();
    private static final ConcurrentHashMap<String, ConcurrentHashMap<String, LongAdder>> SITES =
            new ConcurrentHashMap<>();
    private static final String RUNTIME_PREFIX = RuleTelemetry.class.getPackageName() + ".";
    private static final StackWalker WALKER = StackWalker.getInstance();
    private static volatile boolean sites = false;

    static {
        String dumpPath = System.getProperty("cobolrt.telemetry.dump");
        if (dumpPath != null && !dumpPath.isEmpty()) {
            enabled = true;
            Path target = Path.of(dumpPath);
            Runtime.getRuntime().addShutdownHook(new Thread(() -> {
                try {
                    Path parent = target.getParent();
                    if (parent != null) Files.createDirectories(parent);
                    Files.writeString(target, toJson() + System.lineSeparator(), StandardCharsets.UTF_8);
                } catch (IOException ignored) {
                    // Best-effort telemetry dump on JVM exit; never fail shutdown.
                }
            }, "cobolrt-telemetry-dump"));
        }
        String sitesPath = System.getProperty("cobolrt.telemetry.sites.dump");
        if (sitesPath != null && !sitesPath.isEmpty()) {
            enabled = true;
            sites = true;
            Path target = Path.of(sitesPath);
            Runtime.getRuntime().addShutdownHook(new Thread(() -> {
                try {
                    Path parent = target.getParent();
                    if (parent != null) Files.createDirectories(parent);
                    Files.writeString(target, sitesToJson() + System.lineSeparator(), StandardCharsets.UTF_8);
                } catch (IOException ignored) {
                    // Best-effort telemetry dump on JVM exit; never fail shutdown.
                }
            }, "cobolrt-telemetry-sites-dump"));
        }
    }

    private RuleTelemetry() {}

    /** Whether rule telemetry is currently enabled (default: {@code false}). */
    public static boolean isEnabled() {
        return enabled;
    }

    /** Enables or disables rule telemetry, returning the previous state. */
    public static boolean swapEnabled(boolean on) {
        boolean before = enabled;
        enabled = on;
        return before;
    }

    /** Clears all recorded rule counts. */
    public static void reset() {
        COUNTS.clear();
        SITES.clear();
    }

    /** Turns per-call-site counting on or off (#10821), returning the previous state. */
    public static boolean swapSites(boolean on) {
        boolean before = sites;
        sites = on;
        return before;
    }

    /** Records one execution of {@code ruleId} when telemetry is enabled. */
    public static void hit(String ruleId) {
        if (!enabled) {
            return;
        }
        LongAdder adder = COUNTS.get(ruleId);
        if (adder == null) {
            adder = COUNTS.computeIfAbsent(ruleId, k -> new LongAdder());
        }
        adder.increment();
        if (sites) {
            String site = callSite();
            SITES.computeIfAbsent(site, k -> new ConcurrentHashMap<>())
                    .computeIfAbsent(ruleId, k -> new LongAdder())
                    .increment();
        }
    }

    /** The pseudo rule a sites run counts each runtime call under: evidence that the call ran (#10821). */
    public static final String RAN = "#ran";

    /**
     * Records that the calling port line ran a runtime operation, in a sites run only (a single volatile read
     * otherwise). The exit-route report tells "ran, and no quirk fired here" from "never ran" with it.
     */
    public static void ran() {
        if (!sites) {
            return;
        }
        SITES.computeIfAbsent(callSite(), k -> new ConcurrentHashMap<>())
                .computeIfAbsent(RAN, k -> new LongAdder())
                .increment();
    }

    /** The first frame outside the runtime, as {@code File.java:line}; {@code ?} when the whole stack is runtime. */
    private static String callSite() {
        return WALKER.walk(frames -> frames
                .filter(f -> !f.getClassName().startsWith(RUNTIME_PREFIX))
                .findFirst()
                .map(f -> f.getFileName() + ":" + f.getLineNumber())
                .orElse("?"));
    }

    /** Returns a sorted snapshot of {@code site -> (ruleId -> count)} (#10821). */
    public static Map<String, Map<String, Long>> siteSnapshot() {
        TreeMap<String, Map<String, Long>> out = new TreeMap<>();
        for (Map.Entry<String, ConcurrentHashMap<String, LongAdder>> e : SITES.entrySet()) {
            TreeMap<String, Long> rules = new TreeMap<>();
            for (Map.Entry<String, LongAdder> r : e.getValue().entrySet()) rules.put(r.getKey(), r.getValue().sum());
            out.put(e.getKey(), rules);
        }
        return out;
    }

    /** Formats {@link #siteSnapshot()} as a JSON object string. */
    public static String sitesToJson() {
        StringBuilder sb = new StringBuilder("{");
        boolean first = true;
        for (Map.Entry<String, Map<String, Long>> e : siteSnapshot().entrySet()) {
            if (!first) sb.append(',');
            first = false;
            sb.append('"').append(e.getKey().replace("\\", "\\\\").replace("\"", "\\\"")).append("\":{");
            boolean f2 = true;
            for (Map.Entry<String, Long> r : e.getValue().entrySet()) {
                if (!f2) sb.append(',');
                f2 = false;
                sb.append('"').append(r.getKey()).append("\":").append(r.getValue());
            }
            sb.append('}');
        }
        sb.append('}');
        return sb.toString();
    }

    /** Returns a sorted snapshot of {@code ruleId -> count}. */
    public static Map<String, Long> snapshot() {
        TreeMap<String, Long> out = new TreeMap<>();
        for (Map.Entry<String, LongAdder> e : COUNTS.entrySet()) {
            out.put(e.getKey(), e.getValue().sum());
        }
        return out;
    }

    /** Formats the current {@link #snapshot()} as a JSON object string. */
    public static String toJson() {
        StringBuilder sb = new StringBuilder("{");
        boolean first = true;
        for (Map.Entry<String, Long> e : snapshot().entrySet()) {
            if (!first) sb.append(',');
            first = false;
            sb.append('"').append(e.getKey()).append("\":").append(e.getValue());
        }
        sb.append('}');
        return sb.toString();
    }
}
