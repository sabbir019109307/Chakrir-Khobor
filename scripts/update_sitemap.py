#!/usr/bin/env python3
"""Refresh the homepage sitemap date and list generated canonical job detail pages."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
FEED_PATH = ROOT / "jobs.json"
SITEMAP_PATH = ROOT / "sitemap.xml"
SITE = "https://chakrir-khobor.pages.dev"
BANGLADESH_TZ = ZoneInfo("Asia/Dhaka")


def feed_lastmod() -> str:
    feed = json.loads(FEED_PATH.read_text(encoding="utf-8"))
    raw_updated_at = feed.get("updated_at")
    if not raw_updated_at:
        raise ValueError("jobs.json is missing updated_at; refusing to guess sitemap lastmod")
    updated_at = datetime.fromisoformat(str(raw_updated_at).replace("Z", "+00:00"))
    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=timezone.utc)
    return updated_at.astimezone(BANGLADESH_TZ).date().isoformat()


def update_sitemap() -> bool:
    sitemap = SITEMAP_PATH.read_text(encoding="utf-8")
    lastmod = feed_lastmod()
    pattern = re.compile(
        rf"(<url>\s*<loc>{re.escape(SITE)}/</loc>\s*<lastmod>)[^<]+(</lastmod>)"
    )
    updated, replacements = pattern.subn(
        lambda match: match.group(1) + lastmod + match.group(2),
        sitemap,
        count=1,
    )
    if replacements != 1:
        raise ValueError("Could not find exactly one homepage URL with a lastmod field in sitemap.xml")

    # Replace generated job URLs from the current output directory; leave curated pages untouched.
    updated = re.sub(
        r"\s*<url>\s*<loc>" + re.escape(SITE) + r"/jobs/[^<]+</loc>.*?</url>",
        "",
        updated,
        flags=re.S,
    )
    job_pages = sorted((ROOT / "jobs").glob("*/index.html")) if (ROOT / "jobs").exists() else []
    indexable_pages = []
    for page in job_pages:
        page_html = page.read_text(encoding="utf-8")
        if re.search(r'<meta\\s+name=["\\']robots["\\']\\s+content=["\\']noindex', page_html, re.I):
            continue
        indexable_pages.append(page)
    entries = [
        f"  <url><loc>{SITE}/jobs/{quote(page.parent.name)}/</loc></url>"
        for page in indexable_pages
    ]
    block = "\n" + "\n".join(entries) + "\n" if entries else "\n"
    updated = re.sub(r"</urlset>\s*$", block + "</urlset>\n", updated)
    if updated != sitemap:
        SITEMAP_PATH.write_text(updated, encoding="utf-8")
        return True
    return False


if __name__ == "__main__":
    changed = update_sitemap()
    count = len(list((ROOT / "jobs").glob("*/index.html"))) if (ROOT / "jobs").exists() else 0
    indexable_count = len([page for page in (ROOT / "jobs").glob("*/index.html") if not re.search(r'<meta\\s+name=["\\']robots["\\']\\s+content=["\\']noindex', page.read_text(encoding="utf-8"), re.I)]) if (ROOT / "jobs").exists() else 0
    print(f"Sitemap {'updated' if changed else 'already current'}; homepage lastmod {feed_lastmod()}; indexable job detail URLs: {indexable_count} of {count}.")
