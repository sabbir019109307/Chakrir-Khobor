#!/usr/bin/env python3
"""Refresh the homepage and generated job URLs in the XML sitemap."""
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

    # The all-jobs archive changes when the collected feed changes, so keep its
    # lastmod synchronized with the same verified feed timestamp as the homepage.
    archive_pattern = re.compile(
        rf"(<url>\\s*<loc>{re.escape(SITE)}/all-jobs</loc>\\s*)(?:<lastmod>[^<]+</lastmod>\\s*)?(<changefreq>)"
    )
    updated, archive_replacements = archive_pattern.subn(
        lambda match: match.group(1) + f"<lastmod>{lastmod}</lastmod>" + match.group(2),
        updated,
        count=1,
    )
    if archive_replacements != 1:
        raise ValueError("Could not find exactly one all-jobs URL with a changefreq field in sitemap.xml")

    # Replace generated job details and category pages so removed pages cannot linger.
    updated = re.sub(
        r"\s*<url>\s*<loc>" + re.escape(SITE) + r"/jobs/[^<]+</loc>.*?</url>",
        "",
        updated,
        flags=re.S,
    )
    for category_key in ("government", "private"):
        category_url = f"{SITE}/{category_key}-jobs"
        updated = re.sub(
            r"\s*<url>\s*<loc>" + re.escape(category_url) + r"</loc>.*?</url>",
            "",
            updated,
            flags=re.S,
        )

    entries = []
    for category_key in ("government", "private"):
        category_page = ROOT / f"{category_key}-jobs.html"
        if category_page.exists():
            page_html = category_page.read_text(encoding="utf-8")
            if 'name="robots" content="index,follow"' in page_html:
                entries.append(
                    f"  <url><loc>{SITE}/{category_key}-jobs</loc><lastmod>{lastmod}</lastmod><changefreq>hourly</changefreq><priority>0.85</priority></url>"
                )

    job_pages = sorted((ROOT / "jobs").glob("*/index.html")) if (ROOT / "jobs").exists() else []
    for page in job_pages:
        page_html = page.read_text(encoding="utf-8")
        if 'name="robots" content="noindex,follow"' in page_html:
            continue
        entries.append(f"  <url><loc>{SITE}/jobs/{quote(page.parent.name)}/</loc></url>")

    block = "\n" + "\n".join(entries) + "\n" if entries else "\n"
    updated = re.sub(r"</urlset>\s*$", block + "</urlset>\n", updated)
    if updated != sitemap:
        SITEMAP_PATH.write_text(updated, encoding="utf-8")
        return True
    return False


if __name__ == "__main__":
    changed = update_sitemap()
    job_count = len(list((ROOT / "jobs").glob("*/index.html"))) if (ROOT / "jobs").exists() else 0
    category_count = sum((ROOT / f"{category}-jobs.html").exists() for category in ("government", "private"))
    indexable_count = sum(
        'name="robots" content="noindex,follow"' not in page.read_text(encoding="utf-8")
        for page in (ROOT / "jobs").glob("*/index.html")
    ) if (ROOT / "jobs").exists() else 0
    print(
        f"Sitemap {'updated' if changed else 'already current'}; "
        f"homepage lastmod {feed_lastmod()}; category archives: {category_count}; "
        f"indexable job detail URLs: {indexable_count} of {job_count}."
    )
