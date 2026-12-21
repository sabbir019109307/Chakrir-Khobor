#!/usr/bin/env python3
"""Keep the homepage sitemap lastmod aligned with the latest job-feed update."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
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
        rf"(<url>\\s*<loc>{re.escape(SITE)}/</loc>\\s*<lastmod>)[^<]+(</lastmod>)"
    )
    updated, replacements = pattern.subn(lambda match: match.group(1) + lastmod + match.group(2), sitemap, count=1)
    if replacements != 1:
        raise ValueError("Could not find exactly one homepage URL with a lastmod field in sitemap.xml")
    if updated != sitemap:
        SITEMAP_PATH.write_text(updated, encoding="utf-8")
        return True
    return False


if __name__ == "__main__":
    changed = update_sitemap()
    print(f"Homepage sitemap lastmod {'updated' if changed else 'already current'}: {feed_lastmod()}")
