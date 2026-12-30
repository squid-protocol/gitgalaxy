---
title: One scan, start to finish
description: What happens to 3,737 files in 42 seconds, from the first file check to the finished reports.
---
!film[scan-flow-rainbow](A real scan of a test collection written in many languages. The bar at the bottom is the scan's own clock.)

**1. Choose the files.** The scan found 3,737 files and set 373 aside. Most were hidden, ignored, copied in from elsewhere, or of a type no supported language uses. The `_audit.json` report lists the files left out, with [one exception](page:known-limits).

**2. Read them.** The other 3,364 files held about a million lines in 64 languages and formats. The scan [finds each function and counts its keyword families](page:how-a-function-is-read).

**3. Join them.** It links calls and imports, then [adds the results up](page:from-functions-to-repositories) by file and folder.

**4. Write the reports.** This scan wrote seven files in 42.4 seconds. The data for the 3D view has since become optional, so a scan today writes [six reports](page:reports) unless you ask for it.

One pass over the code produces every report, so they all describe the same version of it.
