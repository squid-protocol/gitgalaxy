#!/usr/bin/env python3
# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Build gitgalaxy.io/docs/ as static files, in the blog's page shell.

    python site/tools/build_docs.py            # write the generated files
    python site/tools/build_docs.py --check    # exit 1 if the committed files are stale

Input : site/docs/catalog.yml (topics -> articles), site/docs/pages/*.md, and the repository files it names.
        A line `!film[name](caption)` in a page shows docs/media/<name>.mp4.
        site/docs/families.yml (the keyword families in plain words) and site/docs/languages.json (the snapshot
        site/tools/docs_languages.py takes of the engine) fill the `!name` marks listed in LANGUAGE_MARKS.
Output: site/docs/index.html, site/docs/<topic>/index.html, site/docs/<topic>/<article>/index.html

There is no sidebar and no page directory. The build fails on a link to a page that does not exist here, and on the
old space vocabulary (JARGON), so neither can come back unnoticed.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

import markdown
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_blog as blog

SITE = Path(__file__).resolve().parent.parent
ROOT = SITE.parent
BASE = "/docs/"
REPO_BLOB = f"{blog.GITHUB_URL}/blob/main/"

JARGON = re.compile(
    r"\b(constellations?|satellites?|stars?|galaxies|holographic|galactic|cosmic|planetary|orbital|nebulae?|telescope"
    r"|physics|god nodes?|omniscien\w+|hyper-\w+|blast engine|zero-trust)\b",
    re.IGNORECASE,
)
RELATED_RE = re.compile(r"^## Related\s*\n.*?(?=^## |\Z)", re.MULTILINE | re.DOTALL)
H1_RE = re.compile(r"\A\s*# [^\n]*\n")
LINK_RE = re.compile(r"\[((?:[^\[\]]|\[[^\]]*\])+)\]\(([^)\s]+)\)")
FILM_RE = re.compile(r"^!film\[([a-z0-9-]+)\]\((.+)\)$", re.MULTILINE)
FENCE_RE = re.compile(r"(^```.*?^```[^\n]*$)", re.MULTILINE | re.DOTALL)


@dataclass
class Article:
    slug: str
    path: Path
    title: str
    description: str
    text: str
    topic_slug: str = ""

    @property
    def url(self) -> str:
        return "/".join(part for part in (BASE.rstrip("/"), self.topic_slug, self.slug) if part) + "/"


@dataclass
class Topic:
    slug: str
    title: str
    description: str
    articles: list[Article]
    page: Article | None = None  # set when the topic is one page, not a list

    @property
    def url(self) -> str:
        return f"{BASE}{self.slug}/"


def read_article(path: Path, slug: str, topic_slug: str = "") -> Article:
    m = blog.FRONT_RE.match(path.read_text(encoding="utf-8"))
    meta = (yaml.safe_load(m.group(1)) or {}) if m else {}
    if not m or not meta.get("title") or not meta.get("description"):
        raise SystemExit(f"{path.name}: front matter needs 'title' and 'description'")
    text = RELATED_RE.sub("", H1_RE.sub("", m.group(2)))
    return Article(slug, path, str(meta["title"]), str(meta["description"]), text, topic_slug)


def load() -> tuple[Article, list[Topic]]:
    front = read_article(SITE / "docs" / "pages" / "index.md", "")
    topics = []
    for t in yaml.safe_load((SITE / "docs" / "catalog.yml").read_text(encoding="utf-8"))["topics"]:
        if "page" in t:
            page = read_article(SITE / "docs" / "pages" / t["page"], t["slug"])
            topics.append(Topic(t["slug"], t["title"], t["description"], [], page))
            continue
        articles = []
        for a in t["articles"]:
            path = SITE / "docs" / "pages" / a["page"] if "page" in a else ROOT / a["source"]
            articles.append(read_article(path, a["slug"], t["slug"]))
        topics.append(Topic(t["slug"], t["title"], t["description"], articles))
    slugs = [t.slug for t in topics] + [a.slug for t in topics for a in t.articles]
    bad = sorted({s for s in slugs if slugs.count(s) > 1 or s == "pages" or not blog.SLUG_RE.match(s)})
    if bad:
        raise SystemExit(f"docs/catalog.yml: bad or repeated slugs: {bad}")
    return front, topics


def _resolve_link(target: str, article: Article, articles: list[Article]) -> str | None:
    """The address for a link in an article, or None when it names a wiki page that is not part of these docs."""
    if target.startswith("page:"):
        for a in articles:
            if a.slug == target[5:]:
                return a.url
        raise SystemExit(f"{article.path.name}: no such docs page: {target}")
    if target.startswith(("https://", "http://", "mailto:", "#", "/")):
        return target
    name, _, anchor = target.partition("#")
    dest = (article.path.parent / name).resolve()
    for a in articles:
        if a.path.resolve() == dest:
            return a.url + (f"#{anchor}" if anchor else "")
    if not dest.is_file():
        raise SystemExit(f"{article.path.name}: broken link: {target}")
    rel = PurePosixPath(dest.relative_to(ROOT).as_posix())
    return None if rel.is_relative_to("docs/wiki") else REPO_BLOB + str(rel)


def _film(m: re.Match[str]) -> str:
    """A short silent film from docs/media (site/docs/media links to it), with controls so a reader can stop it."""
    name, caption = m.group(1), blog.esc(m.group(2))
    for ext in ("mp4", "png"):
        if not (ROOT / "docs" / "media" / f"{name}.{ext}").is_file():
            raise SystemExit(f"no such film: docs/media/{name}.{ext}")
    src = f"{BASE}media/{name}"
    return (
        f'<figure><video src="{src}.mp4" poster="{src}.png" autoplay muted loop playsinline controls '
        f'aria-label="{caption}"></video><figcaption>{caption}</figcaption></figure>'
    )


def _language_data() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    snapshot = json.loads((SITE / "docs" / "languages.json").read_text(encoding="utf-8"))
    groups = yaml.safe_load((SITE / "docs" / "families.yml").read_text(encoding="utf-8"))["groups"]
    described = [key for g in groups for key in g["families"]]
    if sorted(described) != sorted(snapshot["families"]):
        raise SystemExit(
            f"families.yml and languages.json differ: {sorted(set(described) ^ set(snapshot['families']))}"
        )
    return snapshot, groups


def _fold(title: str, body: str, is_open: bool = False) -> str:
    return f"<details{' open' if is_open else ''}><summary>{blog.esc(title)}</summary>\n{body}\n</details>\n"


def _family_tables(groups: list[dict[str, Any]]) -> str:
    out = []
    for g in groups:
        rows = "".join(
            f'<tr><td><a href="{BASE}languages/#{key}">{blog.esc(f["name"])}</a></td><td>{blog.esc(f["text"])}</td></tr>\n'
            for key, f in g["families"].items()
        )
        note = f"<p>{blog.esc(g['note'])}</p>\n" if g.get("note") else ""
        head = "<thead><tr><th>Family</th><th>What it counts</th></tr></thead>"
        out.append(
            _fold(f"{g['title']} ({len(g['families'])})", f"{note}<table>\n{head}\n<tbody>\n{rows}</tbody>\n</table>")
        )
    return "".join(out)


# The same three groups as the README's keyword chart (tests/extraction/keyword_depth/ledger/waves.json).
# The groups are the README's three waves.
WAVES = {1: "Core languages", 2: "Mainframe languages", 3: "All other languages"}
GITHUB = "https://github.com/squid-protocol/gitgalaxy/blob/"
# The heading of each column, with the page on GitHub that covers it in depth.
COLUMNS = (
    ("Language", "generated/docs/language_sheets/README.md"),
    ("Files", "main/gitgalaxy/standards/language_lens.py"),
    ("Functions", "main/docs/func_start_rule_contract.md"),
    ("Types", "main/docs/class_start_rule_contract.md"),
    ("Calls", "main/docs/function_call_graph.md"),
    ("Imports", "generated/docs/graph_shapes/coverage.md"),
    ("Families in this language", "generated/docs/keyword_depth/matrix.md"),
)
STRUCTURE = (("functions", "func_start"), ("types", "class_start"), ("calls", "calls_out"), ("imports", "import"))


def _by_wave(langs: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {n: {k: v for k, v in langs.items() if v["families"] and v["wave"] == n} for n in WAVES}


def _absent(lang: dict[str, Any], family: str) -> str:
    """The cell for something the scan does not record in this language: the same words in both language tables."""
    if family in lang["missing"] or family in lang["families"]:  # calls need functions, so a rule alone is not enough
        return '<td class="gap">not built yet</td>'
    return f'<td class="na">{"not assessed" if family in lang["unchecked"] else "N/A"}</td>'


def _language_tables(langs: dict[str, Any]) -> str:
    def mark(lang: dict[str, Any], part: str, family: str) -> str:
        return '<td class="yes">&#10003;</td>' if lang[part] else _absent(lang, family)

    head = "".join(f'<th><a href="{GITHUB}{page}">{title}</a></th>' for title, page in COLUMNS)
    out = []
    for wave, members in _by_wave(langs).items():
        rows = "".join(
            f'<tr><td><a href="#{key}">{blog.esc(v["name"])}</a></td><td><code>{blog.esc(v["files"][0])}</code></td>'
            f"{''.join(mark(v, part, family) for part, family in STRUCTURE)}<td>{len(v['families'])}</td></tr>\n"
            for key, v in members.items()
        )
        table = f'<table class="langs">\n<thead><tr>{head}</tr></thead>\n<tbody>\n{rows}</tbody>\n</table>'
        out.append(_fold(f"{WAVES[wave]} ({len(members)})", table))
    return "".join(out)


def _known_gaps(langs: dict[str, Any], groups: list[dict[str, Any]]) -> str:
    """Every rule we know is missing, by family, with the construct it should read."""
    names = {key: f["name"] for g in groups for key, f in g["families"].items()}
    items = []
    for key, name in names.items():
        having = [
            f"{v['name']} (<code>{blog.esc(v['missing'][key])}</code>)" for v in langs.values() if key in v["missing"]
        ]
        if having:
            items.append(f"<li><strong>{blog.esc(name)}</strong> ({len(having)}): {', '.join(having)}</li>")
    total = sum(len(v["missing"]) for v in langs.values())
    return _fold(f"Rules not built yet ({total})", "<ul>\n" + "\n".join(items) + "\n</ul>")


EXPLORER = """<link rel="stylesheet" href="/docs/explorer.css">
<div id="explorer" class="explorer">
<div class="pickers">
<label>Language <select id="pick-language"><option value="">Choose a language</option>{languages}</select></label>
<label>Keyword family <select id="pick-family"><option value="">Choose a family</option>{families}</select></label>
</div>
<div id="answer" class="answer" aria-live="polite"></div>
<details id="matrix-fold"><summary>See every language and family at once</summary>
<p class="key">{key}</p>
<p id="matrix-label" class="matrix-label">Point at a square to read it. Select it to see the words.</p>
<div id="matrix" class="matrix"></div>
</details>
<noscript><p>The lookup needs JavaScript. The table below works without it.</p></noscript>
</div>
<script src="/docs/explorer.js" defer></script>"""


def _explorer(langs: dict[str, Any], groups: list[dict[str, Any]]) -> str:
    languages = "".join(
        f'<optgroup label="{WAVES[n]}">'
        + "".join(f'<option value="{k}">{blog.esc(v["name"])}</option>' for k, v in members.items())
        + "</optgroup>"
        for n, members in _by_wave(langs).items()
    )
    families = "".join(
        f'<optgroup label="{blog.esc(g["title"])}">'
        + "".join(
            f'<option value="{k}"{" data-form" if f.get("form") else ""} data-text="{blog.esc(" ".join(x + "." * (x[-1] != ".") for x in (f["text"], f.get("score_note", "")) if x))}">{blog.esc(f["name"])}</option>'
            for k, f in g["families"].items()
        )
        + "</optgroup>"
        for g in groups
    )
    key = " ".join(f'<span><i class="{mark}"></i> {text}: {n:,}</span>' for mark, text, n in _tally(langs, groups))
    return EXPLORER.format(languages=languages, families=families, key=key)


# The marks of the matrix, in the order the page lists them: no score first, then worst to best, as on every chart
# (tests/tools/chart_scale.py has the bands and colors; explorer.js and explorer.css repeat them, and a test compares them).
SCORE_EDGES = (50, 80, 98)
STATUSES = {
    "na": "N/A: the language does not have it",
    "ask": "Not yet assessed",
    "gap": "Not built yet",
    "s1": "Built, not tested",
    "s2": "Built, measured below 50%",
    "s3": "Built, measured 50% to 79%",
    "s4": "Built, measured 80% to 97%",
    "s5": "Built, measured 98% or higher",
}


def _band(score: float) -> str:
    return f"s{2 + sum(score >= edge for edge in SCORE_EDGES)}"


def _tally(langs: dict[str, Any], groups: list[dict[str, Any]]) -> list[tuple[str, str, int]]:
    """How many squares of the matrix carry each mark."""
    count = dict.fromkeys(STATUSES, 0)
    families = [key for g in groups for key in g["families"]]
    for v in langs.values():
        for key in families if v["families"] else ():
            if key in v["families"]:
                score = v["families"][key][0]
                count["s1" if score is None else _band(score)] += 1
            else:
                count["gap" if key in v["missing"] else "ask" if key in v["unchecked"] else "na"] += 1
    return [(mark, text, count[mark]) for mark, text in STATUSES.items()]


def _tally_table(langs: dict[str, Any], groups: list[dict[str, Any]]) -> str:
    rows = _tally(langs, groups)
    total = sum(n for _, _, n in rows)
    body = "".join(
        f'<tr><td><i class="{mark}"></i> {text}</td><td>{n:,}</td><td>{100 * n / total:.0f}%</td></tr>\n'
        for mark, text, n in rows
    )
    head = "<thead><tr><th>Status</th><th>Count</th><th>Share</th></tr></thead>"
    used = sum(1 for v in langs.values() if v["families"])
    return (
        f"<p>{used} languages and {sum(len(g['families']) for g in groups)} families make {total:,} combinations. Each one has a status:</p>\n"
        f'<table class="tally">\n{head}\n<tbody>\n{body}</tbody>\n</table>'
    )


STYLES = '<link rel="stylesheet" href="/docs/explorer.css">\n'
RESULTS = {"functions": "Functions", "calls": "Calls", "imports": "Imports"}


def _measured_rules(langs: dict[str, Any], groups: list[dict[str, Any]]) -> str:
    built = {mark: n for mark, _, n in _tally(langs, groups)}
    scored = sum(built[mark] for mark in ("s2", "s3", "s4", "s5"))
    return f"{scored:,} of {scored + built['s1']:,}"


def _results_counts(langs: dict[str, Any], day: dt.date) -> str:
    tested = {part: sum(1 for v in langs.values() if isinstance(v["results"].get(part), dict)) for part in RESULTS}
    return (
        f"<p>As of {day.day} {day:%B %Y}, functions have been tested in {tested['functions']} languages, calls in "
        f"{tested['calls']} and imports in {tested['imports']}.</p>"
    )


def _percent(value: float | None) -> str:
    return "?" if value is None else f"{value:g}"


def _results_tables(langs: dict[str, Any]) -> str:
    rule = dict(STRUCTURE)

    def cell(lang: dict[str, Any], part: str) -> str:
        result = lang["results"].get(part)
        if not isinstance(result, dict):
            return '<td class="na">not tested</td>' if lang[part] else _absent(lang, rule[part])
        seen_only = part == "calls" and result["by"] == "parser"
        mark = "&dagger;" if seen_only else "*" if result["by"] == "list" else ""
        return f"<td>{_percent(result['found'])} / {_percent(result['right'])}{mark}</td>"

    head = "".join(f"<th>{title}</th>" for title in ("Language", *RESULTS.values()))
    out = [STYLES]
    for wave, members in _by_wave(langs).items():
        rows = "".join(
            f"<tr><td>{blog.esc(v['name'])}</td>{''.join(cell(v, part) for part in RESULTS)}</tr>\n"
            for v in members.values()
        )
        table = f'<table class="results">\n<thead><tr>{head}</tr></thead>\n<tbody>\n{rows}</tbody>\n</table>'
        out.append(_fold(f"{WAVES[wave]} ({len(members)})", table, is_open=wave == 1))
    return "".join(out)


def _links_table(langs: dict[str, Any]) -> str:
    """The languages whose call links were checked by a tool that resolves each call, best recall first."""
    checked = [
        (v["name"], v["results"]["calls"]) for v in langs.values() if "tool" in (v["results"].get("calls") or ())
    ]
    rows = "".join(
        f"<tr><td>{blog.esc(name)}</td><td>{blog.esc(r['tool'])}</td><td>{r['links']:,}</td>"
        f'<td><span class="bar"><i class="{_band(r["found"])}" style="width:{r["found"]}%"></i></span>{r["found"]}%</td><td>{r["right"]}%</td></tr>\n'
        for name, r in sorted(checked, key=lambda item: -item[1]["found"])
    )
    head = "".join(f"<th>{t}</th>" for t in ("Language", "Compared with", "Links", "Found", "Right"))
    return f'{STYLES}<table class="links">\n<thead><tr>{head}</tr></thead>\n<tbody>\n{rows}</tbody>\n</table>'


LANGUAGE_MARKS = (
    "language-counts",
    "explorer",
    "language-table",
    "counted-only",
    "known-gaps",
    "gap-counts",
    "family-count",
    "families",
    "language-list",
    "measured-rules",
    "results-counts",
    "results-table",
    "links-table",
)
MARK_RE = re.compile(rf"(<p>)?!({'|'.join(LANGUAGE_MARKS)})\b(?(1)</p>)")


def _fill_marks(page: str) -> str:
    snapshot, groups = _language_data()
    langs = snapshot["languages"]
    split = [v["name"] for v in langs.values() if v["functions"]]
    counted = [v["name"] for v in langs.values() if not v["families"]]
    day = dt.date.fromisoformat(snapshot["date"])
    link = f'<a href="{BASE}languages/">See what is captured from each one</a>'
    fill = {
        "language-counts": lambda: (
            f"<p>GitGalaxy recognizes {len(langs)} languages and file formats. It reads {len(split)} of them down to individual "
            f"functions. This page describes the scanner as of {day.day} {day:%B %Y}.</p>"
        ),
        "explorer": lambda: _explorer(langs, groups),
        "language-table": lambda: _language_tables(langs),
        "counted-only": lambda: _fold(
            f"Counted only ({len(counted)})",
            "<p>The scan recognizes these formats and counts their files and lines, but does not look inside them: "
            f"{', '.join(counted[:-1])} and {counted[-1]}.</p>",
        ),
        "known-gaps": lambda: _known_gaps(langs, groups),
        "gap-counts": lambda: _tally_table(langs, groups),
        "family-count": lambda: str(len(snapshot["families"])),
        "families": lambda: _family_tables(groups),
        "measured-rules": lambda: _measured_rules(langs, groups),
        "results-counts": lambda: _results_counts(langs, day),
        "results-table": lambda: _results_tables(langs),
        "links-table": lambda: _links_table(langs),
        "language-list": lambda: _fold(
            f"Languages supported ({len(split)})",
            "".join(
                f"<p><strong>{WAVES[n]}.</strong> "
                f"{blog.esc(', '.join(v['name'] for v in members.values() if v['functions']))}.</p>\n"
                for n, members in _by_wave(langs).items()
            )
            + f"<p>{link}.</p>",
        ),
    }
    return MARK_RE.sub(lambda m: fill[m.group(2)](), page)


def render_body(article: Article, articles: list[Article]) -> str:
    def link(m: re.Match[str]) -> str:
        url = _resolve_link(m.group(2), article, articles)
        return m.group(1) if url is None else f"[{m.group(1)}]({url})"

    parts = FENCE_RE.split(article.text)  # odd items are code blocks: left exactly as written
    text = "".join(part if i % 2 else FILM_RE.sub(_film, LINK_RE.sub(link, part)) for i, part in enumerate(parts))
    prose = re.sub(r"`[^`]*`|\]\([^)]*\)", " ", " ".join(parts[::2]))
    found = sorted({w.lower() for w in JARGON.findall(f"{article.title} {article.description} {prose}")})
    if found:
        raise SystemExit(f"{article.path.name}: use plain words instead of {found}")
    rendered = markdown.markdown(text, extensions=["fenced_code", "tables", "toc", "sane_lists"])
    return _fill_marks(rendered) if MARK_RE.search(rendered) else rendered


def shell(title: str, description: str, url: str, body: str) -> str:
    """The blog's page, with Docs as the current section and no blog feed."""
    page = blog.shell(f"{title} | GitGalaxy docs", description, blog.SITE_URL + url, body)
    old = f'<a href="{blog.DOCS_URL}">Docs</a>'
    if old not in page:
        raise SystemExit("build_blog.shell changed its Docs link: update build_docs.shell")
    return page.replace(old, f'<a href="{BASE}" aria-current="page">Docs</a>')


def _crumbs(*trail: tuple[str, str]) -> str:
    links = "".join(f'<a href="{blog.esc(u)}">{blog.esc(n)}</a>' for n, u in (("Docs", BASE), *trail))
    return f'<nav class="crumbs" aria-label="Breadcrumb">{links}</nav>\n'


def render_front(front: Article, topics: list[Topic], articles: list[Article]) -> str:
    cards = "".join(
        f'<li><a href="{t.url}"><strong>{blog.esc(t.title)}</strong><span>{blog.esc(t.description)}</span></a></li>\n'
        for t in topics
    )
    body = (
        f"<article>\n<h1>{blog.esc(front.title)}</h1>\n{render_body(front, articles)}\n</article>\n"
        f'<h2>Read more</h2>\n<ul class="systems">\n{cards}</ul>\n'
    )
    return shell(front.title, front.description, front.url, body)


def render_topic(topic: Topic) -> str:
    rows = "".join(
        f'<li><a class="title" href="{a.url}">{blog.esc(a.title)}</a>'
        f'<span class="desc">{blog.esc(a.description)}</span></li>\n'
        for a in topic.articles
    )
    body = (
        f"{_crumbs()}<h1>{blog.esc(topic.title)}</h1>\n"
        f'<p class="lede">{blog.esc(topic.description)}</p>\n<ul class="entries">\n{rows}</ul>\n'
    )
    return shell(topic.title, topic.description, topic.url, body)


def render_single(page: Article, articles: list[Article]) -> str:
    body = (
        f"{_crumbs()}<article>\n<h1>{blog.esc(page.title)}</h1>\n"
        f'<p class="lede">{blog.esc(page.description)}</p>\n{render_body(page, articles)}\n</article>\n'
    )
    return shell(page.title, page.description, page.url, body)


def render_article(article: Article, topic: Topic, articles: list[Article]) -> str:
    after = topic.articles[topic.articles.index(article) + 1 :]
    following = (
        f'<p class="all-posts">Next: <a href="{after[0].url}">{blog.esc(after[0].title)}</a></p>\n' if after else ""
    )
    body = (
        f"{_crumbs((topic.title, topic.url))}<article>\n<h1>{blog.esc(article.title)}</h1>\n"
        f'<p class="lede">{blog.esc(article.description)}</p>\n{render_body(article, articles)}\n{following}</article>\n'
    )
    return shell(article.title, article.description, article.url, body)


def build() -> dict[Path, str]:
    front, topics = load()
    articles = [front, *(t.page for t in topics if t.page), *(a for t in topics for a in t.articles)]
    out = {BASE: render_front(front, topics, articles)}
    for t in topics:
        out[t.url] = render_single(t.page, articles) if t.page else render_topic(t)
        out.update({a.url: render_article(a, t, articles) for a in t.articles})
    return {SITE / url.strip("/") / "index.html": page for url, page in out.items()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--check", action="store_true", help="exit 1 if the committed files are stale")
    args = ap.parse_args(argv)
    pages = build()
    extra = sorted(set((SITE / "docs").rglob("index.html")) - set(pages))
    if args.check:
        stale = [p for p, s in pages.items() if not p.is_file() or p.read_text(encoding="utf-8") != s] + extra
        for p in stale:
            print(f"stale: {p.relative_to(SITE)} (run python site/tools/build_docs.py)")
        return 1 if stale else 0
    for path, page in pages.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(page, encoding="utf-8", newline="\n")
    for p in extra:
        print(f"no longer in the catalog, delete it: {p.relative_to(SITE)}")
    print(f"{len(pages)} pages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
