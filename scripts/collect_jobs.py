#!/usr/bin/env python3
"""Collect recent recruitment notices from Teletalk Alljobs.

Only notices with a clear recruitment-related title are included.
The original Teletalk URL is retained. Unknown application deadlines
are deliberately left blank rather than guessed.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE = "https://alljobs.teletalk.com.bd"
NOTICE_URL = BASE + "/general-notices"
OUTPUT = Path("jobs.json")
HEADERS = {
    "User-Agent": "ChakrirKhoborBot/1.0 (+https://github.com/sabbir019109307/Chakrir-Khobor)",
    "Accept": "text/html,application/xhtml+xml",
}
RECRUITMENT = re.compile(
    r"নিয়োগ বিজ্ঞপ্তি|নিয়োগ বিজ্ঞপ্তি|জনবল নিয়োগ|জনবল নিয়োগ|নিয়োগের বিজ্ঞপ্তি|"
    r"recruitment notice|job circular|recruitment circular|vacancy announcement",
    re.I,
)
DATE_RE = re.compile(r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})")
BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def parse_date(text: str):
    text = text.translate(BANGLA_DIGITS)
    match = DATE_RE.search(text)
    if not match:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def fetch(url: str) -> str:
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    return response.text


def main() -> None:
    html = fetch(NOTICE_URL)
    soup = BeautifulSoup(html, "html.parser")
    all_links = soup.find_all("a", href=True)
    print(f"DEBUG html_bytes={len(html.encode('utf-8'))} anchors={len(all_links)} headings={len(soup.find_all(['h1','h2','h3','h4']))}")
    today = datetime.now(timezone.utc).date()
    cutoff = today - timedelta(days=45)
    found: dict[str, dict] = {}
    try:
        previous = json.loads(OUTPUT.read_text(encoding="utf-8")).get("jobs", [])
    except (OSError, json.JSONDecodeError):
        previous = []
    previous_by_id = {item.get("id"): item for item in previous if item.get("id")}

    # Teletalk's rendered page may expose cards in HTML with nested headings.
    # Include all card text, since link labels can be empty/icon-only.
    for link in soup.find_all("a", href=True):
        label = " ".join(link.get_text(" ", strip=True).split())
        if not re.search(r"view\s+notice|বিজ্ঞপ্তি দেখুন|দেখুন", label, re.I):
            continue

        container = link
        for _ in range(5):
            if container.parent:
                container = container.parent
            text = " ".join(container.get_text(" ", strip=True).split())
            if len(text) > 45:
                break

        title = ""
        for node in container.find_all(["h1", "h2", "h3", "h4", "strong", "b"]):
            candidate = " ".join(node.get_text(" ", strip=True).split())
            if candidate and RECRUITMENT.search(candidate):
                title = candidate
                break
        if not title:
            # Fallback: choose a meaningful sentence in the card.
            candidates = re.split(r"(?<=[।.!?])\s+", text)
            title = next((x.strip() for x in candidates if RECRUITMENT.search(x)), "")

        if not title or not RECRUITMENT.search(title):
            continue

        published = parse_date(text)
        if published and (published < cutoff or published > today + timedelta(days=1)):
            continue

        url = urljoin(NOTICE_URL, link["href"])
        if not url.startswith(BASE):
            continue

        org = ""
        headings = container.find_all(["h4", "h5", "h6"])
        for node in headings:
            candidate = " ".join(node.get_text(" ", strip=True).split())
            if candidate and candidate != title and len(candidate) < 140:
                org = candidate
                break

        deadline = None
        deadline_match = re.search(
            r"(?:আবেদনের\s*)?(?:শেষ\s*তারিখ|শেষ\s*সময়|আবেদনের\s*শেষ|last\s*date|deadline)"
            r"[^0-9০-৯]{0,30}([০-৯0-9]{1,2}[-/][০-৯0-9]{1,2}[-/]20[০-৯0-9]{2}|20[০-৯0-9]{2}[-/][০-৯0-9]{1,2}[-/][০-৯0-9]{1,2})",
            text,
            re.I,
        )
        if deadline_match:
            deadline = parse_date(deadline_match.group(1))
            if deadline:
                deadline = deadline.isoformat()

        key = url.split("?")[0].rstrip("/")
        found[key] = {
            "id": key,
            "title": title[:240],
            "organization": org[:140],
            "category": "government",
            "published_at": published.isoformat() if published else None,
            "deadline": deadline,
            "source_name": "Teletalk Alljobs",
            "source_url": url,
            "collected_at": datetime.now(timezone.utc).isoformat(),
        }

    print(f"DEBUG matched_recruitment_notices={len(found)}")
    jobs = sorted(
        found.values(),
        key=lambda item: item.get("published_at") or "0000-00-00",
        reverse=True,
    )
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "source": NOTICE_URL,
        "source_name": "Teletalk Alljobs",
        "count": len(jobs),
        "jobs": jobs[:100],
        "note": (
            "Automated public-notice collection. Verify the original source before applying. "
            "A missing deadline means the source card did not expose a reliably parseable date."
        ),
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Collected {len(payload['jobs'])} recent recruitment notices from Teletalk.")


if __name__ == "__main__":
    main()
