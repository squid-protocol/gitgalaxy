"""mkdocs hook: once the new docs are live, publish the moved wiki pages as redirects to gitgalaxy.io/docs/.

The list, and the switch that turns this on, are in site/docs/redirects.yml. While `live` is false this changes nothing.
"""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any

import yaml

MAP = Path(__file__).resolve().parent.parent / "site" / "docs" / "redirects.yml"
NEW = "https://gitgalaxy.io/docs/"

STUB = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>This page has moved</title>
<link rel="canonical" href="{url}">
<meta http-equiv="refresh" content="0; url={url}">
</head>
<body><p>This page has moved to <a href="{url}">{url}</a>.</p></body>
</html>
"""


def load() -> tuple[bool, dict[str, str]]:
    """The switch, and {old wiki page: new address}."""
    data = yaml.safe_load(MAP.read_text(encoding="utf-8"))
    return data["live"] is True, {old: f"{NEW}{new}/" if new else NEW for old, new in data["moved"].items()}


def on_config(config: Any) -> Any:
    config["extra"]["new_docs"] = NEW if load()[0] else ""  # overrides/main.html shows a notice on the pages that stay
    return config


def write_redirects(site_dir: Path, moved: dict[str, str]) -> None:
    for old, url in moved.items():
        page = site_dir / "index.html" if old == "index" else site_dir / old / "index.html"
        if not page.is_file():
            raise SystemExit(f"redirects.yml: the wiki has no page {old}")
        page.write_text(STUB.format(url=html.escape(url)), encoding="utf-8")
    sitemap = site_dir / "sitemap.xml"
    if sitemap.is_file():
        gone = {"" if old == "index" else f"{old}/" for old in moved}
        text = sitemap.read_text(encoding="utf-8")
        text = re.sub(
            r"\s*<url>\s*<loc>https://squid-protocol\.github\.io/gitgalaxy/([^<]*)</loc>.*?</url>",
            lambda m: "" if html.unescape(m.group(1)) in gone else m.group(0),
            text,
            flags=re.DOTALL,
        )
        sitemap.write_text(text, encoding="utf-8")
        (site_dir / "sitemap.xml.gz").unlink(missing_ok=True)  # the compressed copy still lists the old pages


def on_post_build(config: Any) -> None:
    live, moved = load()
    if live:
        write_redirects(Path(config["site_dir"]), moved)
