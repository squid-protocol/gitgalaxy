"""An alternate cut of the CICS-to-Java film: the blocker loop first, then the film as it is.

One stripe per COBOL program of CardDemo. The programs the first survey could not translate whole are dimmed, and
they light up as the recorded history of the translator does. The counts come from
docs/language_status/estate_journey/journey.json. This is history, not part of the film's timed run, and the order
of the stripes is illustrative (the history records how many programs were blocked, not this picture's order).

    python scripts/media/translation_flow_blocker_loop.py --out docs/media/translation-flow-loop

Needs Pillow and ffmpeg (docs tooling only).
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # scripts/media helpers
from _brand import brand
from translation_flow_explainer import (
    BG,
    FPS,
    GREY,
    INK,
    INK2,
    LINE,
    MUTED,
    OK,
    PANEL,
    ROOT,
    C,
    H,
    W,
    f_big,  # fmt: skip
    f_m,
    f_mb,
    f_s,
    f_title,
    rainbow,
    smooth,
    tint,
)

JOURNEY = ROOT / "docs/language_status/estate_journey/journey.json"
FILM = ROOT / "docs/media/translation-flow.mp4"
# the dated points of the history the loop steps through (dates as journey.json prints them)
STEPS = ["2026-10-01", "2026-10-17", "2026-10-19", "2026-10-20", "2026-10-22"]
APPEAR, REPORT, STEP, HOLD = 1.5, 2.0, 1.3, 3.0  # seconds
NODES = [(330, 560, "Blocker report", "names each gap"), (640, 500, "Fix the translator", "pull requests"),
         (950, 560, "Rescan the estate", "count again")]  # fmt: skip


def history() -> tuple[list[tuple[str, int]], int]:
    estate = next(e for e in json.loads(JOURNEY.read_text())["estates"] if e["key"] == "carddemo")
    total = estate["program_basis"]
    steps = []
    for day in STEPS:
        points = [p for p in estate["series"] if p["date"].startswith(day) and p.get("whole") is not None]
        if not points:
            raise SystemExit(f"journey.json has no CardDemo count on {day}")
        steps.append((day, max(p["whole"] for p in points)))
    return steps, total


def frame(t: float, steps: list[tuple[str, int]], total: int) -> Image.Image:
    im = Image.new("RGB", (W, H), BG)
    g = ImageDraw.Draw(im)
    g.text((24, 18), "First, the blocker loop", font=f_title, fill=INK)
    g.text((W - 24, 32), "history of this estate · not part of the timed run", font=f_s, fill=MUTED, anchor="rm")
    g.text((24, 62), f"CardDemo · its {total} COBOL programs, one stripe each", font=f_mb, fill=INK)

    looping = t - APPEAR - REPORT
    i = max(0, min(len(steps) - 1, int(looping // STEP))) if looping >= 0 else 0
    day, whole = steps[i]
    done = looping >= STEP * (len(steps) - 1)
    dim = smooth((t - APPEAR) / 0.8)  # the report lands and the blocked programs fade out

    x0, x1, y0, y1 = 24, W - 24, 92, 330
    w = (x1 - x0) / total
    for n in range(total):
        if t / APPEAR < n / total:
            break
        colour = rainbow(n, total)
        if n >= whole:
            grey = tint(GREY, 0.28)
            colour = tuple(round(colour[k] + (grey[k] - colour[k]) * dim) for k in range(3))
        g.rectangle((x0 + n * w, y0, x0 + (n + 1) * w - 3, y1), fill=colour)

    if t < APPEAR:
        headline, under = "Scan the estate", f"{total} programs"
    elif looping < 0:
        headline = f"Blocker report: {total - whole} of {total} programs blocked"
        under = f"{whole} translate whole · first survey, {day}"
    else:
        headline = f"{whole} of {total} translate whole"
        under = f"{day}"
    if done:
        under = f"{day} · the {total - whole} left are source IBM itself rejects: named, not ported"
    g.text((W // 2, 368), headline, font=f_big, fill=OK if done else INK, anchor="mm")
    g.text((W // 2, 400), under, font=f_m, fill=INK2, anchor="mm")

    if looping >= -0.6:
        phase = (max(0.0, looping) / STEP) % 1.0
        ring = [(330, 560), (640, 500), (950, 560), (640, 628)]
        for k in range(4):
            a, b = ring[k], ring[(k + 1) % 4]
            g.line((a, b), fill=LINE if done else C["harness"], width=3)
        if not done:
            for k in range(3):
                pos = ((phase + k / 3) % 1.0) * 4
                a, b = ring[int(pos) % 4], ring[(int(pos) + 1) % 4]
                f = pos - int(pos)
                px, py = a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f
                g.ellipse((px - 6, py - 6, px + 6, py + 6), fill=C["evidence"])
        for k, (cx, cy, name, sub) in enumerate(NODES):
            lit = not done and int(phase * 3) == k
            g.rounded_rectangle((cx - 115, cy - 34, cx + 115, cy + 34), 10, fill=PANEL,
                                outline=C["harness"] if lit else LINE, width=3 if lit else 2)  # fmt: skip
            g.text((cx, cy - 10), name, font=f_mb, fill=INK, anchor="mm")
            g.text((cx, cy + 14), sub, font=f_s, fill=INK2, anchor="mm")
        g.text((640, 628), "repeat until nothing is left to fix", font=f_s, fill=INK2, anchor="mm",
               stroke_width=6, stroke_fill=BG)  # fmt: skip
    g.text((24, H - 34), "No gaps in your report? This step is skipped.", font=f_mb, fill=C["facts"])
    # a gentle wobble-free progress line, so the reader sees the opening act has an end
    length = APPEAR + REPORT + STEP * (len(steps) - 1) + HOLD
    g.line((24, H - 12, 24 + (W - 150) * min(1.0, t / length), H - 12), fill=C["harness"], width=4)
    return im


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    steps, total = history()
    length = APPEAR + REPORT + STEP * (len(steps) - 1) + HOLD
    work = pathlib.Path(tempfile.mkdtemp(prefix="gg-blockerloop-"))
    for n in range(math.ceil(length * FPS)):
        brand(frame(n / FPS, steps, total)).convert("RGB").save(work / f"f{n:04d}.png")
    intro = work / "intro.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(work / "f%04d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", str(intro)], check=True)  # fmt: skip
    mp4 = a.out + ".mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(intro), "-i", str(FILM), "-filter_complex",
                    "[0:v][1:v]concat=n=2:v=1[v]", "-map", "[v]", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-crf", "20", mp4], check=True)  # fmt: skip
    # The GIF is joined from the lossless intro frames and the film's own GIF, not from the MP4: MP4 noise makes
    # every pixel change between frames, which multiplies a GIF's size.
    gif = (f"[0:v]fps={FPS}[a];[1:v]fps={FPS}[b];[a][b]concat=n=2:v=1,split[c][d];"
           "[c]palettegen=max_colors=192[p];[d][p]paletteuse=dither=none:diff_mode=rectangle")  # fmt: skip
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(work / "f%04d.png"),
                    "-i", str(FILM.with_suffix(".gif")), "-filter_complex", gif, a.out + ".gif"], check=True)  # fmt: skip
    # the still: the end of the loop, which is what this cut adds
    shutil.copy(work / f"f{math.ceil(length * FPS) - 1:04d}.png", a.out + ".png")
    shutil.rmtree(work, ignore_errors=True)
    print(f"{a.out}: {length:.1f} s of blocker loop before the film; steps {steps}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
