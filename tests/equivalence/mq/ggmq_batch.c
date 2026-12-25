/*
 * ggmq_batch.c -- the event sink ggmq.c (the MQI model) writes to in a BATCH step (#11412, register W11). Under CICS the
 * sink is ggcics.c's ggcics_event; a batch step has no CICS stub, so the equivalence harness (tests/tools/equivalence.py)
 * links this beside ggmq.c: each MQI call is a line of $GGCICS_OUT/events.txt, "NNN VERB pgm=batch queue=.. cc=.. rc=..",
 * and the data of a get or put is not kept here (the queues the step leaves, mq.out, are what the harness compares).
 */
#include <stdio.h>
#include <stdlib.h>

void ggcics_event(const char *line, const char *data, int len) {
    static int seq = 0;
    (void)data;
    (void)len;
    const char *d = getenv("GGCICS_OUT");
    char path[4096];
    snprintf(path, sizeof path, "%s/events.txt", d ? d : ".");
    FILE *f = fopen(path, "a");
    if (!f) return;
    seq++;
    int verb = 0;
    while (line[verb] && line[verb] != ' ') verb++;
    fprintf(f, "%03d %.*s pgm=batch%s\n", seq, verb, line, line[verb] ? line + verb : "");
    fclose(f);
}
