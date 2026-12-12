#!/usr/bin/env python3
"""Render "One estate, CICS to Java" from a REAL pipeline run (translation_flow_collect.py's timeline.json).

The film reads like a metabolic map:
- on the left, the estate as a rainbow, one stripe per kind of file the engine read (COBOL programs, copybooks,
  JCL, BMS maps, CSD, Db2 DDL, IMS PSB/DBD, assembler, ...), each with its real count;
- the stripes funnel into the GitGalaxy scan;
- the products are the pills: verified facts, the Spring Boot project, the Java runtime (cobolrt), the det Java
  ("Jobol", by rule, no model), plain Java (a model's rewrite) and the evidence record;
- the tools are the labels on the arrows;
- three loops turn (the mutation loop off the clock: its length is how many mutants are sampled): the equivalence harness (the COBOL under GnuCOBOL with the CICS / Db2 / LE models on one side,
  the Java on the JVM on the other, compared byte for byte), the model's rewrite loop, and the mutation loop that
  tests the harness itself.

A clock along the bottom runs on the run's own time. Each stage plays at its own speed and says how much faster
than real time it is shown. Every count comes from timeline.json, and the script refuses to render one it cannot
back:
- the scan's files and kinds must balance (read + left out = files on disk);
- the det stage must cover every case it lists;
- the mutation stage must carry its ledger's counts.

    python scripts/media/translation_flow_explainer.py --timeline DIR/timeline.json --out docs/media/translation-flow

Needs Pillow, numpy and ffmpeg (docs tooling only).
"""

from __future__ import annotations

import argparse
import colorsys
import json
import math
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # scripts/media helpers
from _brand import brand

ROOT = pathlib.Path(__file__).resolve().parents[2]
W, H, FPS = 1280, 720, 12
SS = 2  # supersampling for the static layer (shapes and arrows)
GIF_FILTER = "scale=1280:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=192[p];[b][p]paletteuse=dither=bayer:bayer_scale=4"
FD = pathlib.Path("/usr/share/fonts/truetype/dejavu")


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FD / name), size)


f_xs = font("DejaVuSans.ttf", 12)
f_s = font("DejaVuSans.ttf", 13)
f_sb = font("DejaVuSans-Bold.ttf", 13)
f_m = font("DejaVuSans.ttf", 14)
f_mb = font("DejaVuSans-Bold.ttf", 15)
f_big = font("DejaVuSans-Bold.ttf", 22)
f_title = font("DejaVuSans-Bold.ttf", 26)
f_code = font("DejaVuSansMono.ttf", 12)

BG, PANEL, INK, INK2, MUTED, LINE = (
    (15, 17, 23),
    (24, 26, 34),
    (240, 239, 236),
    (195, 194, 183),
    (120, 119, 112),
    (60, 61, 70),
)
GREY = (112, 113, 122)
OK = (126, 200, 120)

# one colour per product, as the proof-ladder film: COBOL amber, det Java blue, equal green, mutant red
C = {
    "scan": (236, 239, 244),
    "facts": (236, 190, 90),
    "skeleton": (110, 170, 235),
    "runtime": (90, 200, 210),
    "jobol": (100, 150, 245),
    "native": (170, 135, 245),
    "harness": (52, 205, 140),
    "mutation": (236, 95, 90),
    "evidence": (52, 205, 140),
}

# the estate's kinds of file: (engine language, extension) -> the name a mainframe reader uses
KIND_NAMES = {
    ("cobol", ".cbl"): "COBOL programs",
    ("cobol", ".cob"): "COBOL programs",
    ("cobol", ".cpy"): "COBOL copybooks",
    ("cobol", ".dcl"): "Db2 DCLGEN",
    ("bms", ".bms"): "BMS screen maps",
    ("jcl", ".jcl"): "JCL jobs",
    ("jcl", ".prc"): "JCL procedures",
    ("jcl", ".proc"): "JCL procedures",
    ("jcl", ".template"): "JCL template",
    ("csd", ".csd"): "CICS CSD",
    ("db2_sql", ".ddl"): "Db2 DDL",
    ("db2_sql", ".sql"): "Db2 SQL",
    ("hlasm", ".psb"): "IMS PSB",
    ("hlasm", ".dbd"): "IMS DBD",
    ("hlasm", ".asm"): "Assembler",
    ("hlasm", ".mac"): "Assembler macros",
    ("shell", ".sh"): "Shell scripts",
    ("markdown", ".md"): "Markdown",
    ("plaintext", ".txt"): "Text",
    ("plaintext", ""): "Text, no extension",
    ("rexx", ".rexx"): "REXX",
    ("java", ".java"): "Java",
}


def kind_name(lang: str, ext: str) -> str:
    return KIND_NAMES.get((lang, ext)) or f"{lang} {ext or '(no ext.)'}"


def rainbow(i: int, n: int) -> tuple[int, int, int]:
    h = 0.80 * (i / max(1, n - 1))  # red -> violet, as the scan film
    r, g, b = colorsys.hls_to_rgb(h, 0.58, 0.72)
    return int(r * 255), int(g * 255), int(b * 255)


def tint(c, a):
    return tuple(int(BG[i] + (c[i] - BG[i]) * a) for i in range(3))


def smooth(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def dur(s: float) -> str:
    if s < 60:
        return f"{s:.1f} s"
    m, s = divmod(int(round(s)), 60)
    if m < 60:
        return f"{m} min {s:02d} s"
    h, m = divmod(m, 60)
    return f"{h} h {m:02d} min"


def clock_text(s: float) -> str:
    m, s = divmod(int(s), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


# --- data ----------------------------------------------------------------------------------------------------------
def load(path: pathlib.Path) -> dict:
    tl = json.loads(path.read_text(encoding="utf-8"))
    st = tl["stages"]
    for k in ("scan", "facts", "skeleton", "det", "mutation", "model"):
        if k not in st:
            raise SystemExit(f"refusing to render: timeline has no {k!r} stage")
    scan = st["scan"]
    left = sum(scan["left_out"].values())
    if scan["read"] + left != scan["total"]:
        raise SystemExit(f"refusing to render: read {scan['read']} + left out {left} != {scan['total']} on disk")
    if sum(k["files"] for k in scan["kinds"]) != scan["read"]:
        raise SystemExit("refusing to render: the kinds do not sum to the files read")
    if sum(scan["left_ext"].values()) != left:
        raise SystemExit("refusing to render: the left-out extensions do not sum to the files left out")
    det = st["det"]
    rows = [r for r in det["cases"] if not r.get("skipped")]
    if not rows or len(rows) != len(det["cases"]):
        raise SystemExit("refusing to render: the det stage skipped a case (its corpus was missing)")
    mut = st["mutation"]
    if not mut.get("counts") or not mut.get("chosen"):
        raise SystemExit("refusing to render: the mutation stage has no ledger counts")

    translate = sum(r["translate_seconds"] or 0 for r in rows)
    t_cum, tr_ticks = 0.0, []
    for r in rows:
        t_cum += r["translate_seconds"] or 0
        tr_ticks.append(t_cum)
    proof_ticks = sorted(r["proof_done_at"] - translate for r in rows if r.get("proved") and "proof_done_at" in r)
    prove_s = det["seconds"] - translate
    d = {
        "tl": tl,
        "estate": tl["estate"],
        "date": tl["date"],
        "scan": scan,
        "facts": st["facts"],
        "skeleton": st["skeleton"],
        "cases": len(rows),
        "proved": sum(1 for r in rows if r.get("proved")),
        "statements": sum(r["statements"] or 0 for r in rows),
        "translated": sum(r["translated_statements"] or 0 for r in rows),
        "holes": sum(len(r["holes"] or []) for r in rows),
        "java_lines": det["service_java_lines"],
        "comment_lines": det["comment_lines"],
        "jobs": det["jobs"],
        "mut": mut,
        "model": st["model"],
        "runtime": runtime_size(),
        "kinds": sorted(
            scan["kinds"],
            key=lambda k: (-sum(x["files"] for x in scan["kinds"] if x["lang"] == k["lang"]), k["lang"], -k["files"]),
        ),
        # the stages in order: (key, real seconds, frames, what the bar says)
        "stages": [
            ("scan", scan["seconds"], 48, "GitGalaxy scans the estate"),
            ("facts", st["facts"]["seconds"], 30, "cobol-refractor --scan: the verified facts"),
            ("skeleton", st["skeleton"]["seconds"], 30, "cobol-to-java: the Spring Boot project"),
            ("translate", translate, 48, f"deterministic translator: {len(rows)} cases, by rule"),
            ("prove", prove_s, 84, f"equivalence harness: {len(rows)} cases, {det['jobs']} at a time"),
            ("model", st["model"]["seconds"], 60, "a model rewrites one deterministic port into plain Java"),
            # off the clock: the loop runs as long as the sample asked of it
            (
                "mutation",
                0.0,
                84,
                f"mutation loop on {mut['case'].split('-', 1)[1].upper()}, off the clock: "
                "its length is how many mutants you sample",
            ),
        ],
        "tr_ticks": tr_ticks,
        "proof_ticks": proof_ticks,
    }
    if any(r.get("refuted") for r in rows):
        raise SystemExit("refusing to render: a proof reached an outcome stated infeasible (the claim is wrong)")
    if any("level" not in r for r in rows):
        raise SystemExit("refusing to render: the det stage has no evidence levels (re-run the collector)")
    t_translate = scan["seconds"] + st["facts"]["seconds"] + st["skeleton"]["seconds"]  # where translate starts
    # per PROGRAM, as the evidence report counts: a program stands at the level of its best case, reached when its
    # first case reaches it; a case whose program is a fixture of its own (@case/...) is no program of the estate
    estate = det["estate_programs"]
    by: dict[str, list[tuple[dict, float]]] = {}
    for r, t in zip(rows, tr_ticks, strict=True):
        if not r["program_source"].startswith("@case/"):
            by.setdefault(pathlib.PurePosixPath(r["program_source"]).stem.upper(), []).append((r, t))
    if set(by) - set(estate):
        raise SystemExit(
            f"refusing to render: cases for programs not in the estate scan: {sorted(set(by) - set(estate))}"
        )
    ticks: dict[int, list[float]] = {1: [], 2: [], 3: [], 4: []}
    for cases in by.values():
        for lv in (1, 2, 3, 4):
            when = [t_translate + (t if lv == 1 else r["proof_done_at"]) for r, t in cases if r["level"] >= lv]
            if when:
                ticks[lv].append(min(when))
    l4 = [p for p, cases in by.items() if max(r["level"] for r, _ in cases) >= 4]

    def widest(p):  # the program's L4 case that counts the most branch outcomes: its paragraphs and paths
        return max((r for r, _ in by[p] if r["level"] >= 4), key=lambda r: r["branches"][1])

    no_case = sorted(set(estate) - set(by))
    why = []
    for b in det.get("blockers", []):
        named = sorted(p for p in no_case if p.lower() in b["programs"])
        if named:
            refs = re.findall(r"#\d+", b["summary"] or "")
            why.append((named, b["id"], refs[-1] if refs else f"#{b['issue']}"))
    if sorted(p for named, _, _ in why for p in named) != no_case:
        raise SystemExit(f"refusing to render: programs with no case and no recorded blocker: {no_case}")
    d["ladder"] = {
        "programs": len(estate),
        "ticks": ticks,
        "counts": {lv: len(ts) for lv, ts in ticks.items()},
        "l4_programs": len(l4),
        "l4_cases": sum(len(by[p]) for p in l4),
        "l4_units": sum(r["units"] for p in l4 for r, _ in by[p]),
        "l4_paragraphs": sum(widest(p)["paragraphs"][1] for p in l4),
        "l4_branches": sum(widest(p)["branches"][1] for p in l4),
        "no_case": why,
    }
    if d["proved"] != len(proof_ticks):
        raise SystemExit("refusing to render: a passing case has no proof time")
    return d


def runtime_size() -> dict:
    """The Java runtime every det port ships with: gitgalaxy/tools/cobol_to_java/det/cobolrt, counted in this tree."""
    rt = ROOT / "gitgalaxy" / "tools" / "cobol_to_java" / "det" / "cobolrt"
    files = [p for p in rt.rglob("*.java") if p.is_file()]
    lines = sum(sum(1 for _ in p.open(encoding="utf-8", errors="replace")) for p in files)
    return {"classes": len(files), "lines": lines, "packages": sorted({p.parent.name for p in files} - {"cobolrt"})}


# --- layout (1x pixels) --------------------------------------------------------------------------------------------
STRIPE_X0, STRIPE_X1, STRIPE_Y0 = 22, 214, 84
PILLS = {
    "scan": (292, 280, 478, 404),
    "facts": (520, 70, 722, 168),
    "skeleton": (766, 70, 990, 168),
    "runtime": (1036, 70, 1258, 168),
    "jobol": (636, 208, 884, 328),
    "native": (1010, 208, 1258, 310),
}
LADDER = (528, 546, 1012, 680)  # the evidence ladder under the harness: L1-L4, the harness's own levels
LOOPS = {  # centre, radius
    "harness": ((760, 458), 82),
    "mutation": ((420, 560), 70),
    "model": ((1134, 470), 74),
}
# arrows: (from, to, label, label position offset, which stage lights them)
EDGES = [
    ("scan", ((478, 300), (500, 220), (500, 120), (520, 119)), "cobol-refractor", (446, 212), "facts"),
    ("facts", ((722, 119), (744, 119), (744, 119), (766, 119)), "cobol-to-java", (700, 50), "skeleton"),
    (
        "skeleton",
        ((878, 168), (878, 192), (800, 190), (790, 208)),
        "deterministic translator · no model",
        (556, 176),
        "translate",
    ),
    ("runtime", ((1100, 168), (1100, 196), (900, 200), (884, 236)), "linked into every port", (960, 176), "translate"),
    ("jobol", ((884, 262), (930, 262), (960, 262), (1010, 262)), "model (opt-in)", (900, 240), "model"),
    ("jobol", ((760, 328), (760, 350), (760, 356), (760, 374)), "prove", (770, 344), "prove"),
    ("native", ((1134, 310), (1134, 340), (1134, 370), (1134, 396)), "", (0, 0), "model"),
    ("model", ((1073, 512), (1000, 540), (900, 500), (844, 470)), "the same harness", (905, 524), "model"),
    ("harness", ((683, 487), (620, 512), (540, 532), (492, 548)), "mutate the port", (566, 500), "mutation"),
    ("mutation", ((469, 508), (540, 470), (620, 460), (679, 470)), "sharper scenarios", (488, 450), "mutation"),
]
LOOP_STATIONS = {
    "harness": [
        (90, "scenarios + injected faults"),
        (150, "COBOL · GnuCOBOL + CICS / Db2 / LE models"),
        (30, "Java · the port on the JVM + cobolrt"),
    ],
    "mutation": [(90, "mutate"), (270, "re-prove: killed or survived"), (180, "survivors reviewed")],
    "model": [(90, "rewrite"), (0, "compile"), (270, "prove"), (180, "fix")],
}


def bez(p, t):
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = p
    u = 1 - t
    return (
        u**3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t**3 * x3,
        u**3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t**3 * y3,
    )


def stripes(d):
    """(y0, y1, colour, kind) of each stripe, and the funnel slot (y0, y1) it lands in on the scan pill."""
    kinds = d["kinds"]
    n = len(kinds)
    h = min(30, 500 / n)
    x0, y0, x1, y1 = PILLS["scan"]
    slot_y0, slot_y1 = y0 + 8, y1 - 8
    per = (slot_y1 - slot_y0) / d["scan"]["read"]  # to scale: px per file read
    out, acc = [], slot_y0
    for i, k in enumerate(kinds):
        sy0 = STRIPE_Y0 + i * h
        f = k["files"] * per
        out.append({"y0": sy0, "y1": sy0 + h - 2, "c": rainbow(i, n), "k": k, "s0": acc, "s1": acc + f})
        acc += f
    return out, h


# --- static layer --------------------------------------------------------------------------------------------------
def arrow_head(g, tip, ang, c, k, size=9):
    x, y = tip
    a1, a2 = ang + math.radians(150), ang - math.radians(150)
    g.polygon(
        [(x * k, y * k), ((x + size * math.cos(a1)) * k, (y + size * math.sin(a1)) * k),
         ((x + size * math.cos(a2)) * k, (y + size * math.sin(a2)) * k)],
        fill=c,
    )  # fmt: skip


def draw_edge(g, pts, c, k, width=3):
    poly = [bez(pts, i / 40) for i in range(41)]
    g.line([(x * k, y * k) for x, y in poly], fill=c, width=width * k, joint="curve")
    (xa, ya), (xb, yb) = poly[-3], poly[-1]
    arrow_head(g, poly[-1], math.atan2(yb - ya, xb - xa), c, k)


def draw_loop(g, key, c, k, lit):
    (cx, cy), r = LOOPS[key]
    w = 4 if lit else 2
    g.arc([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k], 0, 360, fill=c, width=w * k)
    for deg in (45, 135, 225, 315):  # clockwise arrowheads round the loop
        a = math.radians(deg)
        tip = (cx + r * math.cos(a), cy + r * math.sin(a))
        arrow_head(g, tip, a + math.pi / 2, c, k, size=10)


def static_layer(d, lit: dict[str, str]) -> Image.Image:
    """Shapes only, supersampled: lit[key] is 'off' | 'on' | 'done' for every pill, loop and edge stage."""
    k = SS
    im = Image.new("RGB", (W * k, H * k), BG)
    g = ImageDraw.Draw(im)
    st, _ = stripes(d)
    scan_state = lit["scan"]
    # funnel ribbons, stripe -> its to-scale slot on the scan pill
    if scan_state != "off":
        for s in st:
            top = [bez(((STRIPE_X1, s["y0"]), (250, s["y0"]), (262, s["s0"]), (PILLS["scan"][0], s["s0"])), i / 30)
                   for i in range(31)]  # fmt: skip
            bot = [bez(((STRIPE_X1, s["y1"]), (250, s["y1"]), (262, s["s1"]), (PILLS["scan"][0], s["s1"])), i / 30)
                   for i in range(31)]  # fmt: skip
            g.polygon([(x * k, y * k) for x, y in top + bot[::-1]], fill=tint(s["c"], 0.42))
    for s in st:
        g.rectangle([STRIPE_X0 * k, s["y0"] * k, STRIPE_X1 * k, s["y1"] * k], fill=tint(s["c"], 0.85))
    # left-out block
    ly0 = st[-1]["y1"] + 14
    g.rounded_rectangle([STRIPE_X0 * k, ly0 * k, STRIPE_X1 * k, (ly0 + 74) * k], 6 * k, fill=(40, 41, 49))
    # edges
    for src, pts, _lbl, _pos, stage in EDGES:
        state = lit[stage]
        col = LINE if state == "off" else (C.get(src, INK2) if state == "on" else tint(C.get(src, INK2), 0.75))
        draw_edge(g, pts, col, k, width=2 if state == "off" else 3)
    # loops
    for key in LOOPS:
        state = lit[key]
        col = LINE if state == "off" else (C[key] if key != "model" else C["native"])
        draw_loop(g, key, col if state != "done" else tint(col, 0.8), k, state != "off")
    # pills
    for key, (x0, y0, x1, y1) in PILLS.items():
        state = lit[key]
        c = C[key]
        fill = PANEL if state == "off" else tint(c, 0.16 if state == "on" else 0.12)
        out = LINE if state == "off" else (c if state == "on" else tint(c, 0.7))
        g.rounded_rectangle([x0 * k, y0 * k, x1 * k, y1 * k], 10 * k, fill=fill, outline=out,
                            width=(3 if state == "on" else 2) * k)  # fmt: skip
    x0, y0, x1, y1 = LADDER
    state = lit["ladder"]
    c = C["evidence"]
    g.rounded_rectangle([x0 * k, y0 * k, x1 * k, y1 * k], 10 * k,
                        fill=PANEL if state == "off" else tint(c, 0.12),
                        outline=LINE if state == "off" else (c if state == "on" else tint(c, 0.7)),
                        width=(3 if state == "on" else 2) * k)  # fmt: skip
    return im.resize((W, H), Image.LANCZOS)


RUNGS = [
    (1, "translated whole, no hole"),
    (2, "equal on every scenario"),
    (3, "every live paragraph run"),
    (4, "every branch outcome run"),
]


def ladder_text(g, d, state, real):
    """The harness's levels, L1-L4, per program of the estate: each rung fills as programs reach it on the run's
    clock; then what the L4 programs ran, and the programs no case runs with the blocker the repo records."""
    x0, y0, x1, y1 = LADDER
    on = state != "off"
    lad = d["ladder"]
    n_prog = lad["programs"]
    txt(g, (x0 + 12, y0 + 8), "Evidence ladder", f_mb, INK if on else MUTED)
    txt(g, (x0 + 150, y0 + 11), f"per program · {n_prog} in the estate", f_xs, MUTED)
    for i, (lv, name) in enumerate(RUNGS):
        y = y0 + 38 + i * 16
        txt(g, (x0 + 12, y), f"L{lv}", f_sb, C["evidence"] if on else MUTED, "lm")
        txt(g, (x0 + 40, y), name, f_s, INK2 if on else MUTED, "lm")
        bx0, bx1 = x0 + 232, x1 - 70
        g.rounded_rectangle([bx0, y - 4, bx1, y + 4], 4, fill=LINE)
        n = sum(1 for t in lad["ticks"][lv] if t <= real) if on else 0
        if n and (bx1 - bx0) * n / n_prog >= 10:
            g.rounded_rectangle([bx0, y - 4, bx0 + (bx1 - bx0) * n / n_prog, y + 4], 4, fill=C["evidence"])
        if on:
            txt(g, (bx1 + 8, y), f"{n}/{n_prog}", f_sb, INK, "lm")
    if state == "done":
        txt(g, (x0 + 12, y0 + 106),
            f"at L4: {lad['l4_cases']} cases · {lad['l4_units']:,} scenarios · all {lad['l4_paragraphs']} paragraphs · "
            f"all {lad['l4_branches']:,} branch paths", f_xs, INK2, "lm")  # fmt: skip
        notes = [f"{', '.join(named)}: no case, source IBM rejects ({ref})" for named, _id, ref in lad["no_case"]]
        for k, note in enumerate(notes[:1]):
            txt(g, (x0 + 12, y0 + 122 + k * 15), note, f_xs, MUTED, "lm")
        secs = dict((s, r) for s, r, _, _ in d["stages"])["prove"]
        chip = dur(secs)
        tw = g.textlength(chip, font=f_sb)
        g.rounded_rectangle([x1 - tw - 22, y0 + 9, x1 - 8, y0 + 27], 6, fill=tint(C["evidence"], 0.35))
        g.text((x1 - 15, y0 + 18), chip, font=f_sb, fill=INK, anchor="rm")


# --- text and live parts (1x, every frame) -------------------------------------------------------------------------
def txt(g, xy, s, f, c, anchor="la"):
    g.text(xy, s, font=f, fill=c, anchor=anchor, stroke_width=2, stroke_fill=BG)


def pill_text(g, d, key, state, frac, real_in):
    """The pill's title, its lines (the counts appear when its stage is done, or tick while it runs) and timer."""
    x0, y0, x1, y1 = PILLS[key]
    sc, sk, m, mo, rt = d["scan"], d["skeleton"], d["mut"], d["model"], d["runtime"]
    title = {
        "scan": "GitGalaxy scan",
        "facts": "Verified facts",
        "skeleton": "Spring Boot project",
        "runtime": "Java runtime (cobolrt)",
        "jobol": "Jobol: deterministic Java",
        "native": "Plain Java",
    }[key]
    n_tr = sum(1 for t in d["tr_ticks"] if t <= real_in) if key == "jobol" and state == "on" else d["cases"]
    lines = {
        "scan": [f"{sc['read']} files read · {len(sc['kinds'])} kinds",
                 f"{sc['loc']:,} lines · {len(sc['reports'])} reports"],
        "facts": ["layouts, CICS, Db2, BMS, JCL", f"{d['facts']['clean_files']} files in the clean room"],
        "skeleton": [f"{sk['java_files']} Java files · {sk['controllers']} REST",
                     f"{sk['tickets']} port tickets · worklist"],
        "runtime": [f"{rt['classes']} classes · {rt['lines']:,} lines",
                    "CICS · Db2 · LE · batch · IMS · MQ"],
        "jobol": [
            "by rule, no model",
            f"{d['comment_lines']:,} comment lines: the COBOL kept",
            f"{n_tr}/{d['cases']} cases translated"
            if state == "on"
            else f"{d['cases']} cases · {d['statements']:,} stmts, all translated · {d['holes']} holes"
            if d["translated"] == d["statements"]
            else f"{d['cases']} cases · {d['translated']:,}/{d['statements']:,} stmts · {d['holes']} holes",
        ],
        "native": [f"{mo['model'].capitalize()} rewrote READACCT",
                   f"{mo['files_written']} classes · {mo['tokens'] // 1000}k tokens"],
    }[key]  # fmt: skip
    ti = INK if state != "off" else MUTED
    txt(g, (x0 + 12, y0 + 10), title, f_mb, ti)
    if key == "runtime" or state != "off":  # the runtime is in the tree before the run starts
        for i, ln in enumerate(lines):
            txt(g, (x0 + 12, y0 + 34 + i * 19), ln, f_s, INK2 if state != "off" or key == "runtime" else MUTED)
    stage_of = {
        "scan": "scan",
        "facts": "facts",
        "skeleton": "skeleton",
        "jobol": "translate",
        "native": "model",
    }
    if key in stage_of and state == "done" and not (key == "native" and "blockers" in ORDER):
        secs = dict((s, r) for s, r, _, _ in d["stages"])[stage_of[key]]
        chip = dur(secs)
        tw = g.textlength(chip, font=f_sb)
        cy = y1 - 17
        g.rounded_rectangle([x1 - tw - 22, cy - 9, x1 - 8, cy + 9], 6, fill=tint(C[key], 0.35))
        g.text((x1 - 15, cy), chip, font=f_sb, fill=INK, anchor="rm")


def loop_text(g, d, key, state, real_in):
    (cx, cy), r = LOOPS[key]
    col = (C[key] if key != "model" else C["native"]) if state != "off" else MUTED
    for deg, lbl in LOOP_STATIONS[key]:
        a = math.radians(deg)
        x, y = cx + (r + 10) * math.cos(a), cy - (r + 10) * math.sin(a)
        anchor = "lm" if deg in (0, 30) else "rm" if deg in (150, 180) else "mb" if deg == 90 else "mt"
        if key == "harness" and deg == 90:
            x, anchor = x - 8, "rb"
        if key == "harness" and deg in (30, 150):  # the two sides, two lines each
            head, tail = lbl.split(" · ", 1)
            dx = 1 if deg == 30 else -1
            txt(g, (x + dx * 2, y - 9), head + (" side" if head in ("COBOL", "Java") else ""), f_sb,
                INK if state != "off" else MUTED, anchor)  # fmt: skip
            for j, part in enumerate(wrap(tail, 26)):
                txt(g, (x + dx * 2, y + 8 + j * 15), part, f_xs, INK2 if state != "off" else MUTED, anchor)
            continue
        txt(g, (x, y), lbl, f_xs, INK2 if state != "off" else MUTED, anchor)
    m, mo = d["mut"], d["model"]
    if key == "harness":
        txt(g, (cx, cy - 30), "Equivalence", f_mb, INK if state != "off" else MUTED, "mm")
        txt(g, (cx, cy - 12), "harness", f_mb, INK if state != "off" else MUTED, "mm")
        if state != "off":
            n = sum(1 for t in d["proof_ticks"] if t <= real_in) if state == "on" else d["proved"]
            txt(g, (cx, cy + 12), f"{n}/{d['cases']} equal", f_big, col, "mm")
            txt(g, (cx, cy + 34), "byte for byte", f_xs, INK2, "mm")
    elif key == "mutation":
        txt(g, (cx, cy - 22), "Mutation", f_mb, INK if state != "off" else MUTED, "mm")
        txt(
            g,
            (cx, cy - 4),
            "loop" if "blockers" in ORDER else "loop · L5",
            f_mb,
            INK if state != "off" else MUTED,
            "mm",
        )
        if state == "done":
            c = m["counts"]
            txt(g, (cx, cy + 16), f"{m['chosen']} of {m['mutants']} sampled", f_xs, INK2, "mm")
            txt(g, (cx, cy + 32), f"{c['killed'] + c['timeout']} killed · {c['survived']} lived", f_sb, col, "mm")
    elif key == "model":
        txt(g, (cx, cy - 22), "Rewrite", f_mb, INK if state != "off" else MUTED, "mm")
        txt(g, (cx, cy - 4), "loop", f_mb, INK if state != "off" else MUTED, "mm")
        if state == "done":
            tries = "first try" if mo["first_try"] else "after fixes"
            txt(g, (cx, cy + 16), f"{mo['scenarios']} equal", f_sb, col, "mm")
            txt(g, (cx, cy + 32), tries, f_xs, INK2, "mm")


def wrap(s: str, n: int) -> list[str]:
    out, cur = [], ""
    for w in s.split():
        if cur and len(cur) + 1 + len(w) > n:
            out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return out + ([cur] if cur else [])


def estate_text(g, d, appear: float):
    st, h = stripes(d)
    sc = d["scan"]
    txt(g, (STRIPE_X0, 62), f"{d['estate_label']} · {sc['total']} files", f_mb, INK)
    for i, s in enumerate(st):
        if appear < (i + 1) / (len(st) + 1):
            continue
        yc = (s["y0"] + s["y1"]) / 2
        txt(g, (STRIPE_X0 + 8, yc), kind_name(s["k"]["lang"], s["k"]["ext"]), f_sb, INK, "lm")
        txt(g, (STRIPE_X1 - 8, yc), str(s["k"]["files"]), f_sb, INK, "rm")
    if appear >= 1:
        ly0 = st[-1]["y1"] + 14
        left = sum(sc["left_out"].values())
        txt(g, (STRIPE_X0 + 8, ly0 + 8), f"{left} left out, each with a reason", f_sb, INK2)
        exts = list(sc["left_ext"].items())
        shown = [f"{e or 'no ext.'} {n}" for e, n in exts[:4]]
        rest = sum(n for _, n in exts[4:])
        parts = shown + ([f"other {rest}"] if rest else [])
        for j, ln in enumerate([" · ".join(parts[:2]), " · ".join(parts[2:])]):
            txt(g, (STRIPE_X0 + 8, ly0 + 28 + j * 17), ln, f_xs, MUTED)


def edge_labels(g, lit):
    for src, _pts, lbl, pos, stage in EDGES:
        if lbl:
            txt(g, pos, lbl, f_code, INK2 if lit[stage] != "off" else MUTED)


# --- particles -----------------------------------------------------------------------------------------------------
def particles(g, d, stage, frac, fi):
    """Dots on what is running now: kinds into the scan, along an arrow, or round a loop."""

    def dot(x, y, c, r=3):
        g.ellipse([x - r, y - r, x + r, y + r], fill=c)

    if stage == "scan":
        st, _ = stripes(d)
        for j, s in enumerate(st):
            for q in range(2):
                t = ((fi * 0.035) + q * 0.5 + j * 0.13) % 1
                ya, yb = (s["y0"] + s["y1"]) / 2, (s["s0"] + s["s1"]) / 2
                x, y = bez(((STRIPE_X1, ya), (250, ya), (262, yb), (PILLS["scan"][0], yb)), t)
                dot(x, y, s["c"], 3)
        return
    for src, pts, _lbl, _pos, stg in EDGES:
        if (stg == stage and stage not in ("prove", "mutation")) or (
            stg == stage and src in ("jobol", "harness", "mutation") and stage in ("prove", "mutation")
        ):
            c = C.get(src, INK)
            for q in range(4):
                t = (fi * 0.04 + q / 4) % 1
                dot(*bez(pts, t), c, 3)
    loop = {"prove": "harness", "model": "model", "mutation": "mutation", "blockers": "blockers"}.get(stage)
    if stage == "model":
        loops = ["model", "harness"]
    elif loop:
        loops = [loop] + (["harness"] if stage == "mutation" else [])
    else:
        loops = []
    for key in loops:
        (cx, cy), r = LOOPS[key]
        c = C[key] if key != "model" else C["native"]
        n = 10 if key == "harness" else 7
        for q in range(n):
            a = -(fi * 0.09) + q * 2 * math.pi / n  # clockwise on screen
            if key == "mutation" and q % 3 == 0:
                c2 = (240, 240, 240)
            else:
                c2 = c
            dot(cx + r * math.cos(a), cy + r * math.sin(a), c2, 4)


# --- the optional blocker loop (--blockers) -------------------------------------------------------------------------
JOURNEY = ROOT / "docs/language_status/estate_journey/journey.json"


def add_blocker_loop(d, key: str) -> None:
    """One more loop, in the free space over the scan: the blocker report, fix, rescan. Its count is the estate's
    programs the translator could not yet do whole, counted down from its first recorded count to its best, so it
    runs off the clock. Each loop whose length varies shows an estimate in place of a run time."""
    estate = next(e for e in json.loads(JOURNEY.read_text(encoding="utf-8"))["estates"] if e["key"] == key)
    total = estate["program_basis"]
    whole = [p["whole"] for p in estate["series"] if p.get("whole") is not None]
    if not whole:
        raise SystemExit(f"refusing to render: {JOURNEY.name} has no {key} count")
    d["blockers"] = {"total": total, "first": total - whole[0], "last": total - max(whole)}
    C["blockers"] = (240, 150, 80)
    LOOPS["blockers"] = ((362, 164), 64)
    ORDER.insert(1, "blockers")
    LIGHTS["blockers"] = ["blockers"]
    ALL_KEYS[:] = [*PILLS, *LOOPS, *ORDER, "ladder"]
    # the stream now goes scan -> loop -> verified facts
    EDGES[0] = ("facts", ((426, 160), (466, 150), (480, 119), (520, 119)), "cobol-refractor", (446, 186), "facts")
    EDGES.append(("blockers", ((362, 280), (362, 262), (362, 248), (362, 230)), "", (0, 0), "blockers"))
    # and what the harness finds goes back: the translator is fixed and the Jobol written again, never edited by hand
    EDGES.append(("harness", ((818, 399), (850, 378), (856, 356), (846, 331)), "", (0, 0), "prove"))
    d["stages"].insert(
        1, ("blockers", 0.0, 84, "blocker report: fix, rescan, repeat until no program we can fix is blocked")
    )
    # a model's time depends on the program and the model: the rewrite stage leaves the clock as well
    d["stages"] = [(k, 0.0 if k == "model" else secs, n, lbl) for k, secs, n, lbl in d["stages"]]


# about how long each loop takes on this estate, in the colour key of its loop: estimates, not measurements
# (docs/language_status/loop_time_estimates.md)
ESTIMATE = {
    "blockers": "est. ~3 days",
    "harness": "est. ~4 days",
    "native": "est. ~1 day",
    "mutation": "est. ~3 weeks",
}


def estimate_chip(g, x, y, key):
    """The time of a loop whose length is not the pipeline's to say."""
    tw = g.textlength(ESTIMATE[key], font=f_sb)
    g.rounded_rectangle([x - tw / 2 - 7, y - 9, x + tw / 2 + 7, y + 9], 6, fill=tint(C[key], 0.35))
    g.text((x, y), ESTIMATE[key], font=f_sb, fill=INK, anchor="mm")


def blocker_text(g, d, state, frac):
    (cx, cy), r = LOOPS["blockers"]
    on = state != "off"
    b = d["blockers"]
    txt(g, (cx, cy - r - 14), "blocker report", f_mb, INK if on else MUTED, "mm")
    txt(g, (cx, cy - 20), "programs", f_xs, INK2 if on else MUTED, "mm")
    if not on:
        return
    # the estate's programs, then those blocked, counted down with a little of the stage left to hold
    if state != "done" and frac < 0.2:
        count, under = str(b["total"]), "in the estate"
    else:
        step = 1.0 if state == "done" else min(1.0, max(0.0, frac - 0.4) / 0.45)
        n = round(b["first"] - (b["first"] - b["last"]) * step)
        count = f"{n}/{b['total']}"
        under = "blocked" if n > b["last"] else f"IBM rejects {n}"
    txt(g, (cx, cy + 4), count, f_big, C["blockers"], "mm")
    txt(g, (cx, cy + 30), under, f_s, INK2, "mm")
    txt(g, (cx - r - 14, cy - 8), "fix", f_code, INK2, "rm")
    txt(g, (cx - r - 14, cy + 10), "rescan", f_code, INK2, "rm")
    estimate_chip(g, cx - r - 34, cy - 46, "blockers")


def improve_label(g, lit):
    """The return arrow from the harness to the Jobol."""
    on = lit["prove"] != "off"
    txt(g, (862, 340), "differences: fix the translator", f_code, INK2 if on else MUTED)
    if on:
        estimate_chip(g, 894, 370, "harness")


def loop_chips(g, lit):
    """The other two loops whose time varies, with --blockers."""
    (mx, my), mr = LOOPS["mutation"]
    (rx, ry), rr = LOOPS["model"]
    if lit["mutation"] != "off":
        estimate_chip(g, mx - mr - 30, my + 66, "mutation")
    if lit["model"] != "off":
        estimate_chip(g, rx + rr + 6, ry + 86, "native")


# --- frames --------------------------------------------------------------------------------------------------------
ORDER = ["scan", "facts", "skeleton", "translate", "prove", "model", "mutation"]
# what each stage lights (pills / loops / edge-stage keys)
LIGHTS = {
    "scan": ["scan"],
    "facts": ["facts"],
    "skeleton": ["skeleton"],
    "translate": ["jobol", "translate", "runtime"],
    "prove": ["harness", "ladder", "prove"],
    "model": ["native", "model"],
    "mutation": ["mutation"],
}
ALL_KEYS = [*PILLS, *LOOPS, *ORDER, "ladder"]


def lit_state(done: int, active: str | None) -> dict[str, str]:
    lit = dict.fromkeys(ALL_KEYS, "off")
    lit["runtime"] = "done"  # in the tree before the run
    for s in ORDER[:done]:
        for k in LIGHTS[s]:
            lit[k] = "done"
    if active:
        for k in LIGHTS[active]:
            lit[k] = "on"
    return lit


INTRO, HOLD = 30, 240


def render(d) -> list[Image.Image]:
    frames = []
    cache: dict[tuple, Image.Image] = {}

    def base(done, active):
        key = (done, active)
        if key not in cache:
            cache[key] = static_layer(d, lit_state(done, active))
        return cache[key]

    total = sum(s[1] for s in d["stages"])
    starts, acc = {}, 0.0
    for key, secs, _n, _lbl in d["stages"]:
        starts[key] = acc
        acc += secs

    def compose(done, active, real, frac, fi, appear=1.0, speed=None, label=""):
        im = base(done, active).copy()
        g = ImageDraw.Draw(im)
        lit = lit_state(done, active)
        title = (
            "CICS to Java Translation Workflow - data from 1 estate"
            if "blockers" in ORDER
            else "One estate, COBOL and CICS to Java"
        )
        txt(g, (24, 16), title, f_title, INK)
        txt(g, (W - 24, 24), f"one real run · {d['date']}", f_s, MUTED, "ra")
        estate_text(g, d, appear)
        edge_labels(g, lit)
        real_in = real - starts.get(active, 0) if active else 0
        ladder_text(g, d, lit["ladder"], real)
        for key in PILLS:
            pill_text(g, d, key, lit[key], frac, real_in)
        for key in LOOPS:
            if key == "blockers":
                blocker_text(g, d, lit[key], frac)
            else:
                loop_text(g, d, key, lit[key], real_in)
        if "blockers" in ORDER:
            loop_chips(g, lit)
            improve_label(g, lit)
        if active:
            particles(g, d, active, frac, fi)
        clock_bar(g, d, real, total, active, speed, label)
        return im

    for i in range(INTRO):
        frames.append(compose(0, None, 0.0, 0.0, i, appear=smooth(i / (INTRO - 8))))
    fi = INTRO
    for n, (key, secs, nf, label) in enumerate(d["stages"]):
        speed = secs / (nf / FPS)
        for i in range(nf):
            frac = (i + 1) / nf
            real = starts[key] + secs * frac
            frames.append(compose(n, key, real, frac, fi, speed=speed, label=label))
            fi += 1
    for i in range(HOLD):
        frames.append(compose(len(ORDER), None, total, 1.0, fi))
        fi += 1
    return frames


def clock_bar(g, d, real, total, active, speed, label):
    x0, x1, y = 24, 1150, 704
    frac = real / total if total else 0
    done = active is None and real >= total - 1e-6
    g.rounded_rectangle([x0, y - 3, x1, y + 3], 3, fill=LINE)
    if (x1 - x0) * frac >= 8:
        g.rounded_rectangle([x0, y - 3, x0 + (x1 - x0) * frac, y + 3], 3, fill=OK if done else C["skeleton"])
    if done:
        left = (
            f"{round(total / 60)} min machine time + weeks of engineering"
            if "blockers" in ORDER
            else f"{dur(total)} of machine time"
        )
        mo = d["model"]
        right = (f"{d['scan']['total']} files → {d['cases']} cases in Java, {d['proved']} equal · {d['ladder']['counts'][4]} of {d['ladder']['programs']} programs at L4"
                 f"   ·   model rewrite: a recorded run ({mo['issue']})")  # fmt: skip
    elif active is None:
        left, right = "00:00", "the estate, as the engine sorts it"
    else:
        varies = active == "blockers" or (active in ("mutation", "model") and "blockers" in ORDER)
        left = ESTIMATE["native" if active == "model" else active] if varies else clock_text(real)
        if active in ("mutation", "blockers") or (active == "model" and "blockers" in ORDER):
            right = label
        else:
            right = (
                f"{label}   ·   real time, shown {speed:,.0f}× faster" if speed >= 1.5 else f"{label}   ·   real time"
            )
    g.text((x0, y - 10), left, font=f_mb, fill=INK, anchor="lb", stroke_width=3, stroke_fill=BG)
    g.text((x1, y - 10), right, font=f_s, fill=INK2, anchor="rb", stroke_width=3, stroke_fill=BG)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--timeline", type=pathlib.Path, required=True)
    ap.add_argument("--label", default="CardDemo", help="the estate's name on the film")
    ap.add_argument("--out", required=True)
    ap.add_argument(
        "--blockers", metavar="ESTATE_KEY", help="add the blocker-report loop, from that estate in journey.json"
    )
    ap.add_argument("--still", action="store_true", help="write only <out>.png (the final frame), for layout work")
    a = ap.parse_args()
    d = load(a.timeline)
    d["estate_label"] = a.label
    if a.blockers:
        add_blocker_loop(d, a.blockers)
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    frames = render(d)
    if a.still:
        brand(frames[-1]).convert("RGB").save(str(out) + ".png")
        return 0
    fdir = pathlib.Path(tempfile.mkdtemp(prefix="gg-transflow-"))
    for i, im in enumerate(frames):
        brand(im).convert("RGB").save(fdir / f"f{i:04d}.png")
    pat = str(fdir / "f%04d.png")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", pat, "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-crf", "20", str(out) + ".mp4"], check=True)  # fmt: skip
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", pat, "-vf", GIF_FILTER,
                    str(out) + ".gif"], check=True)  # fmt: skip
    shutil.copy(fdir / f"f{len(frames) - 1:04d}.png", str(out) + ".png")
    shutil.rmtree(fdir, ignore_errors=True)
    print(f"{out}: {len(frames)} frames ({len(frames) / FPS:.1f} s); {d['cases']} cases, {d['proved']} equal")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
