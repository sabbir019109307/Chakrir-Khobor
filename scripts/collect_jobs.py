#!/usr/bin/env python3
"""Collect active government jobs and recruitment notices from Teletalk Alljobs.

The collector deliberately avoids inventing deadlines. It keeps original source
links, de-duplicates by source URL/job ID, and preserves first_seen metadata.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from io import BytesIO
from urllib.parse import parse_qs, urljoin, urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup


def render_official_page(
    url: str,
    allowed_hosts: set[str],
    load_more_text: str | None = None,
    click_text: str | None = None,
) -> tuple[str, str]:
    """Render a first-party careers page when its vacancy list is JavaScript-driven.

    Chromium keeps normal certificate validation enabled. Redirects outside the
    explicitly allowed employer host list are rejected before returned HTML is used.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Playwright is not installed for browser-rendered careers pages") from exc

    browser_headers = {
        **HEADERS,
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
    }
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            context = browser.new_context(
                user_agent=browser_headers["User-Agent"],
                locale="en-US",
                timezone_id="Asia/Dhaka",
            )
            page = context.new_page()
            page.set_default_navigation_timeout(45000)
            page.goto(url, wait_until="domcontentloaded")
            # Give client-side lists time to hydrate and insert vacancy links.
            page.wait_for_timeout(3500)
            # Some official career portals reveal only the first batch of vacancies.
            # When explicitly requested, expand their own "Load more" control before
            # parsing; never follow links outside the approved employer host.
            if load_more_text:
                for _ in range(12):
                    try:
                        more_button = page.get_by_role(
                            "button",
                            name=re.compile(re.escape(load_more_text), re.I),
                        )
                        if not more_button.count() or not more_button.first.is_visible():
                            break
                        more_button.first.click(timeout=2500)
                        page.wait_for_timeout(900)
                    except Exception:
                        break
            popup_pages = []
            circular_download_urls = []
            circular_request_urls = []
            if click_text:
                # Alljobs may add the circular control after the first render,
                # then open the PDF as a popup or as a browser download. Capture
                # those events while waiting for the actual clickable control.
                page.on("popup", lambda popup: popup_pages.append(popup))
                page.on("download", lambda download: circular_download_urls.append(download.url))

                def capture_circular_request(request):
                    request_url = str(getattr(request, "url", "") or "")
                    if safe_teletalk_notice_pdf_url(request_url):
                        circular_request_urls.append(request_url)

                page.on("request", capture_circular_request)
                page.on(
                    "response",
                    lambda response: capture_circular_request(response.request),
                )

                pattern = re.compile(re.escape(click_text), re.I)
                clickable = page.locator("button, a, [role='button']").filter(has_text=pattern)
                try:
                    target = clickable.first if clickable.count() else page.get_by_text(pattern).first
                    target.wait_for(state="visible", timeout=12000)
                    try:
                        target.click(timeout=5000)
                    except Exception:
                        target.click(timeout=3000, force=True)
                    page.wait_for_timeout(1800)
                except Exception:
                    pass

            if popup_pages:
                page = popup_pages[0]
                try:
                    page.wait_for_load_state("domcontentloaded", timeout=10000)
                except Exception:
                    pass

            captured_pdf_url = next(
                (
                    candidate
                    for candidate in circular_download_urls + circular_request_urls
                    if safe_teletalk_notice_pdf_url(candidate)
                ),
                None,
            )
            final_url = captured_pdf_url or page.url
            parsed = urlparse(final_url)
            host = (parsed.hostname or "").lower().rstrip(".")
            is_approved_pdf = safe_teletalk_notice_pdf_url(final_url)
            if parsed.scheme != "https" or (host not in allowed_hosts and not is_approved_pdf):
                raise ValueError("Rendered careers page redirected outside the approved HTTPS host")
            try:
                html = page.content()
            except Exception as page_content_error:
                # Chromium's built-in PDF viewer may not expose page HTML. Keep
                # the validated final URL so the caller can fetch the PDF itself.
                html = ""
                if not is_approved_pdf:
                    raise page_content_error

            if click_text and not is_approved_pdf and not circular_download_urls and not circular_request_urls and not popup_pages:
                try:
                    control_texts = page.locator("button, a, [role='button']").all_inner_texts()
                    body_text = clean(page.locator("body").inner_text(timeout=3000))[:900]
                    diagnostics = {
                        "title": page.title()[:160],
                        "controls": [clean(value)[:100] for value in control_texts[:20]],
                        "body": body_text,
                    }
                    html += "\\n<!-- CHAKRI-RENDER-DEBUG:" + json.dumps(
                        diagnostics, ensure_ascii=False
                    ) + " -->"
                except Exception:
                    pass

            return html, final_url
        finally:
            browser.close()

BASE = "https://alljobs.teletalk.com.bd"
JOBS_URL = BASE + "/jobs?keyword=&orgid=1&posted=YES"
NOTICE_URL = BASE + "/general-notices"
BCC_HOME = "https://erecruitment.bcc.gov.bd/exam/home?lang=bn"
OUTPUT = Path("jobs.json")
DEBUG_INFO: dict[str, dict] = {}
BANGLADESH_TIMEZONE = ZoneInfo("Asia/Dhaka")


def bangladesh_today(current_time: datetime | None = None) -> date:
    """Return the Bangladesh calendar date, independent of the runner's UTC date."""
    instant = current_time or datetime.now(timezone.utc)
    return instant.astimezone(BANGLADESH_TIMEZONE).date()


HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; ChakrirKhoborBot/1.0; +https://github.com/sabbir019109307/Chakrir-Khobor)",
    "Accept": "text/html,application/xhtml+xml",
}

# Retry temporary network failures on official career pages. This helps when a
# source has a short DNS/connection outage; it never bypasses HTTPS validation.
RETRY_STATUS_CODES = (429, 500, 502, 503, 504)
HTTP_SESSION = requests.Session()
HTTP_RETRY = Retry(
    total=3,
    connect=3,
    read=2,
    status=3,
    backoff_factor=1.0,
    status_forcelist=RETRY_STATUS_CODES,
    allowed_methods=frozenset({"GET"}),
    raise_on_status=False,
)
HTTP_ADAPTER = HTTPAdapter(max_retries=HTTP_RETRY)
HTTP_SESSION.mount("https://", HTTP_ADAPTER)
HTTP_SESSION.mount("http://", HTTP_ADAPTER)


BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
DATE_RE = re.compile(r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})")
JOB_ID_RE = re.compile(r"\bGJOB\d{3,}\b", re.I)
RECRUITMENT = re.compile(
    r"নিয়োগ বিজ্ঞপ্তি|নিয়োগ বিজ্ঞপ্তি|জনবল নিয়োগ|জনবল নিয়োগ|নিয়োগের বিজ্ঞপ্তি|"
    r"শূন্য পদে|পদে নিয়োগ|recruitment notice|job circular|recruitment circular|vacancy",
    re.I,
)
EXCLUDE_NOTICE = re.compile(
    r"পরীক্ষা|ফলাফল|রেজাল্ট|স্থগিত|সময়সূচি|সময়সূচি|প্রবেশপত্র|"
    r"মৌখিক|ব্যবহারিক|লিখিত|exam|result|admit card|viva|schedule|postponed",
    re.I,
)


def clean(value: str) -> str:
    return " ".join(value.split())


def parse_date(text: str):
    match = DATE_RE.search(text.translate(BANGLA_DIGITS))
    if not match:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def fetch_soup(url: str) -> BeautifulSoup:
    response = HTTP_SESSION.get(url, headers=HEADERS, timeout=40)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    DEBUG_INFO[url] = {"status": response.status_code, "html_bytes": len(response.content), "anchors": len(soup.find_all("a", href=True)), "headings": len(soup.find_all(["h1", "h2", "h3", "h4", "h5"])), "job_codes": len(JOB_ID_RE.findall(response.text)), "page_title": clean(soup.title.get_text(" ", strip=True)) if soup.title else None}
    return soup


def same_source(url: str) -> bool:
    """Accept only real Teletalk hosts, not lookalike suffixes or credential URLs."""
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        port = parsed.port
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https") or parsed.username or parsed.password:
        return False
    if not (host == "teletalk.com.bd" or host.endswith(".teletalk.com.bd")):
        return False
    return (parsed.scheme == "https" and port in (None, 443)) or (
        parsed.scheme == "http" and port in (None, 80)
    )



DIVISION_DISTRICTS = {
  "dhaka": [
    "dhaka",
    "ঢাকা",
    "faridpur",
    "ফরিদপুর",
    "gazipur",
    "গাজীপুর",
    "gopalganj",
    "গোপালগঞ্জ",
    "kishoreganj",
    "কিশোরগঞ্জ",
    "madaripur",
    "মাদারীপুর",
    "manikganj",
    "মানিকগঞ্জ",
    "munshiganj",
    "মুন্সীগঞ্জ",
    "narayanganj",
    "নারায়ণগঞ্জ",
    "narsingdi",
    "নরসিংদী",
    "rajbari",
    "রাজবাড়ী",
    "shariatpur",
    "শরীয়তপুর",
    "tangail",
    "টাঙ্গাইল"
  ],
  "chattogram": [
    "chattogram",
    "চট্টগ্রাম",
    "bandarban",
    "বান্দরবান",
    "brahmanbaria",
    "ব্রাহ্মণবাড়িয়া",
    "chandpur",
    "চাঁদপুর",
    "cumilla",
    "কুমিল্লা",
    "কক্সবাজার",
    "cox's bazar",
    "cox`s bazar",
    "feni",
    "ফেনী",
    "khagrachhari",
    "খাগড়াছড়ি",
    "lakshmipur",
    "লক্ষ্মীপুর",
    "noakhali",
    "নোয়াখালী",
    "rangamati",
    "রাঙ্গামাটি"
  ],
  "rajshahi": [
    "rajshahi",
    "রাজশাহী",
    "bogura",
    "বগুড়া",
    "chapainawabganj",
    "চাঁপাইনবাবগঞ্জ",
    "joypurhat",
    "জয়পুরহাট",
    "naogaon",
    "নওগাঁ",
    "natore",
    "নাটোর",
    "pabna",
    "পাবনা",
    "sirajganj",
    "সিরাজগঞ্জ"
  ],
  "khulna": [
    "khulna",
    "খুলনা",
    "bagerhat",
    "বাগেরহাট",
    "chuadanga",
    "চুয়াডাঙ্গা",
    "jashore",
    "যশোর",
    "jhenaidah",
    "ঝিনাইদহ",
    "kushtia",
    "কুষ্টিয়া",
    "magura",
    "মাগুরা",
    "meherpur",
    "মেহেরপুর",
    "narail",
    "নড়াইল",
    "satkhira",
    "সাতক্ষীরা"
  ],
  "barishal": [
    "barishal",
    "বরিশাল",
    "barguna",
    "বরগুনা",
    "bhola",
    "ভোলা",
    "jhalokati",
    "ঝালকাঠি",
    "patuakhali",
    "পটুয়াখালী",
    "pirojpur",
    "পিরোজপুর"
  ],
  "sylhet": [
    "sylhet",
    "সিলেট",
    "habiganj",
    "হবিগঞ্জ",
    "moulvibazar",
    "মৌলভীবাজার",
    "sunamganj",
    "সুনামগঞ্জ"
  ],
  "rangpur": [
    "rangpur",
    "রংপুর",
    "dinajpur",
    "দিনাজপুর",
    "gaibandha",
    "গাইবান্ধা",
    "kurigram",
    "কুড়িগ্রাম",
    "lalmonirhat",
    "লালমনিরহাট",
    "nilphamari",
    "নীলফামারী",
    "panchagarh",
    "পঞ্চগড়",
    "thakurgaon",
    "ঠাকুরগাঁও"
  ],
  "mymensingh": [
    "mymensingh",
    "ময়মনসিংহ",
    "ময়মনসিংহ",
    "jamalpur",
    "জামালপুর",
    "netrokona",
    "নেত্রকোনা",
    "sherpur",
    "শেরপুর"
  ]
}

DISTRICT_NAMES = {
    "dhaka": ["Dhaka", "ঢাকা"], "faridpur": ["Faridpur", "ফরিদপুর"],
    "gazipur": ["Gazipur", "গাজীপুর"], "gopalganj": ["Gopalganj", "গোপালগঞ্জ"],
    "kishoreganj": ["Kishoreganj", "কিশোরগঞ্জ"], "madaripur": ["Madaripur", "মাদারীপুর"],
    "manikganj": ["Manikganj", "মানিকগঞ্জ"], "munshiganj": ["Munshiganj", "মুন্সীগঞ্জ"],
    "narayanganj": ["Narayanganj", "নারায়ণগঞ্জ", "নারায়ণগঞ্জ"], "narsingdi": ["Narsingdi", "নরসিংদী"],
    "rajbari": ["Rajbari", "রাজবাড়ী", "রাজবাড়ী"], "shariatpur": ["Shariatpur", "শরীয়তপুর", "শরীয়তপুর"],
    "tangail": ["Tangail", "টাঙ্গাইল"], "chattogram": ["Chattogram", "Chittagong", "চট্টগ্রাম"],
    "bandarban": ["Bandarban", "বান্দরবান"], "brahmanbaria": ["Brahmanbaria", "ব্রাহ্মণবাড়িয়া", "ব্রাহ্মণবাড়িয়া"],
    "chandpur": ["Chandpur", "চাঁদপুর"], "cumilla": ["Cumilla", "Comilla", "কুমিল্লা"],
    "coxsbazar": ["Cox's Bazar", "Coxs Bazar", "কক্সবাজার"], "feni": ["Feni", "ফেনী"],
    "khagrachhari": ["Khagrachhari", "Khagrachari", "খাগড়াছড়ি", "খাগড়াছড়ি"],
    "lakshmipur": ["Lakshmipur", "লক্ষ্মীপুর"], "noakhali": ["Noakhali", "নোয়াখালী", "নোয়াখালী"],
    "rangamati": ["Rangamati", "রাঙ্গামাটি", "রাঙামাটি"], "rajshahi": ["Rajshahi", "রাজশাহী"],
    "bogura": ["Bogura", "Bogra", "বগুড়া", "বগুড়া"], "chapainawabganj": ["Chapainawabganj", "Chapai Nawabganj", "চাঁপাইনবাবগঞ্জ"],
    "joypurhat": ["Joypurhat", "জয়পুরহাট", "জয়পুরহাট"], "naogaon": ["Naogaon", "নওগাঁ"],
    "natore": ["Natore", "নাটোর"], "pabna": ["Pabna", "পাবনা"], "sirajganj": ["Sirajganj", "সিরাজগঞ্জ"],
    "khulna": ["Khulna", "খুলনা"], "bagerhat": ["Bagerhat", "বাগেরহাট"],
    "chuadanga": ["Chuadanga", "চুয়াডাঙ্গা", "চুয়াডাঙ্গা"], "jashore": ["Jashore", "Jessore", "যশোর"],
    "jhenaidah": ["Jhenaidah", "ঝিনাইদহ"], "kushtia": ["Kushtia", "কুষ্টিয়া", "কুষ্টিয়া"],
    "magura": ["Magura", "মাগুরা"], "meherpur": ["Meherpur", "মেহেরপুর"],
    "narail": ["Narail", "নড়াইল", "নড়াইল"], "satkhira": ["Satkhira", "Sathkhira", "সাতক্ষীরা"],
    "barishal": ["Barishal", "বরিশাল"], "barguna": ["Barguna", "বরগুনা"],
    "bhola": ["Bhola", "ভোলা"], "jhalokati": ["Jhalokati", "ঝালকাঠি"],
    "patuakhali": ["Patuakhali", "পটুয়াখালী", "পটুয়াখালী"], "pirojpur": ["Pirojpur", "পিরোজপুর"],
    "sylhet": ["Sylhet", "সিলেট"], "habiganj": ["Habiganj", "হবিগঞ্জ"],
    "moulvibazar": ["Moulvibazar", "মৌলভীবাজার"], "sunamganj": ["Sunamganj", "সুনামগঞ্জ"],
    "rangpur": ["Rangpur", "রংপুর"], "dinajpur": ["Dinajpur", "দিনাজপুর"],
    "gaibandha": ["Gaibandha", "গাইবান্ধা"], "kurigram": ["Kurigram", "কুড়িগ্রাম", "কুড়িগ্রাম"],
    "lalmonirhat": ["Lalmonirhat", "লালমনিরহাট"], "nilphamari": ["Nilphamari", "নীলফামারী"],
    "panchagarh": ["Panchagarh", "পঞ্চগড়", "পঞ্চগড়"], "thakurgaon": ["Thakurgaon", "ঠাকুরগাঁও"],
    "mymensingh": ["Mymensingh", "ময়মনসিংহ", "ময়মনসিংহ"], "jamalpur": ["Jamalpur", "জামালপুর"],
    "netrokona": ["Netrokona", "নেত্রকোনা"], "sherpur": ["Sherpur", "শেরপুর"],
}

DISTRICT_LABELS = {
    key: aliases[0] for key, aliases in DISTRICT_NAMES.items()
}

# Map a district to a division only when its official district name is explicit.
# Normalize punctuation so variants such as Cox's Bazar match safely.
def district_name_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").casefold())


DISTRICT_TO_DIVISION = {
    district: division
    for division, names in DIVISION_DISTRICTS.items()
    for district, aliases in DISTRICT_NAMES.items()
    if district_name_key(aliases[0]) in {district_name_key(name) for name in names}
}


def infer_division_from_districts(districts: list[str]) -> str | None:
    """Infer a division only when every explicitly named district belongs to it."""
    if not districts:
        return None
    divisions = {DISTRICT_TO_DIVISION.get(district) for district in districts}
    if len(divisions) == 1 and None not in divisions:
        return next(iter(divisions))
    return None


# Search every district, not only Mymensingh and nearby districts. Keep the
# original high-value terms first, then query all remaining official district names.
LOCATION_SEARCH_TERMS = tuple(dict.fromkeys((
    "Mymensingh", "Jamalpur", "Netrokona", "Sherpur", "Tangail", "Kishoreganj",
) + tuple(aliases[0] for aliases in DISTRICT_NAMES.values())))


def infer_districts(value: str) -> list[str]:
    """Return explicitly named districts, excluding postings clearly scoped to a whole division."""
    text = clean(str(value or "")).casefold().replace(chr(96), "'")
    if not text or re.search(
        r"anywhere\s+in\s+bangladesh|বাংলাদেশের\s+যেকোনো\s+স্থানে|সারা\s+বাংলাদেশ",
        text,
        re.I,
    ):
        return []
    matches = []
    for district, aliases in DISTRICT_NAMES.items():
        for alias in aliases:
            alias_text = alias.casefold().replace(chr(96), "'")
            if re.fullmatch(r"[a-z][a-z' ]*", alias_text):
                match = re.search(
                    rf"(?<![a-z]){re.escape(alias_text)}(?![a-z])", text
                )
                if not match:
                    continue
                position, end_position = match.start(), match.end()
            else:
                position = text.find(alias_text)
                if position < 0:
                    continue
                end_position = position + len(alias_text)

            following = text[end_position:]
            # Bengali aliases need the same suffix guard as Latin aliases.
            # This avoids treating "ময়মনসিংহ বিভাগ" as "ময়মনসিংহ জেলা".
            if (
                re.match(r"\s*(?:dvn|division)\b", following, re.I)
                or re.match(r"\s*বিভাগ(?:\s|[^\w]|$)", following)
            ):
                continue
            matches.append((position, district))
            break
    ordered = []
    for _, district in sorted(matches, key=lambda item: item[0]):
        if district not in ordered:
            ordered.append(district)
    return ordered



def infer_division(value: str):
    """Return the first explicitly named division/district in the source text."""
    text = clean(str(value or "")).casefold()
    # Some Teletalk application hosts use abbreviations instead of district names.
    host_aliases = {
        "dcfeni": "chattogram",
        "sylvat": "sylhet",
        "dcrajshahi": "rajshahi",
        "dcdhaka": "dhaka",
        "dckhulna": "khulna",
        "dcrangpur": "rangpur",
        "dcmymensingh": "mymensingh",
        "dcbarishal": "barishal",
    }
    candidates = []
    for alias, division in host_aliases.items():
        position = text.find(alias)
        if position >= 0:
            candidates.append((position, division))
    for division, names in DIVISION_DISTRICTS.items():
        for name in names:
            position = text.find(name.casefold())
            if position >= 0:
                candidates.append((position, division))
    return min(candidates, default=(None, None), key=lambda item: item[0])[1]

def same_bcc_source(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme == "https" and parsed.netloc.lower() in {"erecruitment.bcc.gov.bd", "bcc.gov.bd"}


def nearest_card(node, marker: str):
    current = node
    best = node
    for _ in range(8):
        if current.parent is None:
            break
        current = current.parent
        text = clean(current.get_text(" ", strip=True))
        if marker.lower() in text.lower():
            best = current
            # Prefer the smallest ancestor that also contains a link.
            if current.find("a", href=True):
                return current
    return best


def collect_api_jobs(found: dict[str, dict], today: date) -> int:
    """Collect Teletalk notices plus nationwide district searches beyond the default first page."""
    endpoint = BASE + "/api/v1/published-jobs/search"
    query_errors = []
    search_terms = ("",) + LOCATION_SEARCH_TERMS

    def fetch_search(keyword: str):
        try:
            response = requests.get(
                endpoint,
                params={"searchKeyword": keyword},
                headers={**HEADERS, "Accept": "application/json"},
                timeout=12,
            )
            response.raise_for_status()
            return keyword, response, None
        except requests.RequestException as exc:
            return keyword, None, exc

    # Probe the default endpoint first. If it and the first district query
    # both return a server/network failure, the shared API is likely down:
    # skip the remaining identical endpoint calls and preserve prior jobs.
    # If a district query succeeds, continue the full district coverage.
    successful_searches = 0
    prefetched_results = [fetch_search("")]
    remaining_terms = list(LOCATION_SEARCH_TERMS)
    skipped_search_terms = 0

    def is_transient_outage(result):
        error = result[2]
        if error is None:
            return False
        status = getattr(getattr(error, "response", None), "status_code", None)
        return status in {500, 502, 503, 504} or isinstance(
            error, (requests.ConnectionError, requests.Timeout)
        )

    if prefetched_results[0][2] is not None and remaining_terms:
        first_district = remaining_terms.pop(0)
        district_probe = fetch_search(first_district)
        prefetched_results.append(district_probe)
        if is_transient_outage(prefetched_results[0]) and is_transient_outage(district_probe):
            skipped_search_terms = len(remaining_terms)
            remaining_terms = []

    with ThreadPoolExecutor(max_workers=6) as pool:
        search_results = prefetched_results + list(pool.map(fetch_search, remaining_terms))
        for keyword, response, request_error in search_results:
            label = keyword or "(default search)"
            if request_error:
                query_errors.append(
                    f"{label}: {type(request_error).__name__}: {request_error}"
                )
                continue

            if response is None:
                query_errors.append(f"{label}: no response returned")
                continue
            try:
                payload = response.json()
            except ValueError as exc:
                query_errors.append(f"{label}: invalid JSON response: {exc}")
                continue
            records = payload.get("govtJobs") if isinstance(payload, dict) else None
            if not isinstance(records, list):
                query_errors.append(f"{label}: response did not contain a govtJobs list")
                continue
            successful_searches += 1

            for job in records:
                if not isinstance(job, dict):
                    continue
                job_id = str(job.get("job_primary_id") or "").strip()
                title = clean(str(job.get("job_title_bn") or job.get("job_title") or ""))
                title_english = clean(str(job.get("job_title_en") or job.get("job_title") or ""))
                org = clean(str(job.get("org_name_bn") or job.get("org_name") or ""))
                org = org.replace("Feni Distric", "Feni District")
                if not job_id or not title:
                    continue
                deadline_raw = str(job.get("deadline_date") or "").strip()
                deadline = parse_date(deadline_raw) if deadline_raw else None
                if deadline and deadline < today:
                    continue
                source_url = str(job.get("application_site_url") or "").strip()
                if not same_source(source_url):
                    source_url = BASE + "/"
                else:
                    parsed_source = urlparse(source_url)
                    source_url = parsed_source._replace(
                        scheme="https", netloc=parsed_source.hostname
                    ).geturl()
                published_raw = str(
                    job.get("published_date") or job.get("publish_date") or job.get("created_at") or ""
                )
                published = parse_date(published_raw) if published_raw else None
                if published and published > today:
                    published = None
                # Teletalk occasionally exposes placeholder dates decades before a live vacancy.
                # Do not publish an implausible old date as a verified posting date.
                if published and published < today - timedelta(days=365 * 5):
                    published = None
                location_parts = list(dict.fromkeys(
                    clean(str(job.get(k) or ""))
                    for k in (
                        "district", "district_name", "location", "job_location",
                        "address", "org_address", "workplace"
                    )
                    if clean(str(job.get(k) or ""))
                ))
                # The official DME 2026 circular explicitly states that these
                # vacancies are for the Bangladesh Madrasah Teachers Training
                # Institute (BMTTI), Gazipur. Do not infer this from the Teletalk
                # host alone; require the exact circular path.
                source_parts = urlparse(source_url)
                if (
                    source_parts.hostname == "dme.teletalk.com.bd"
                    and source_parts.path.rstrip("/") == "/dme_2026"
                ):
                    location_parts.append(
                        "বাংলাদেশ মাদ্রাসা শিক্ষক প্রশিক্ষণ ইনস্টিটিউট (বিএমটিটিআই), গাজীপুর"
                    )
                location_parts = list(dict.fromkeys(location_parts))
                title_location = " ".join(value for value in (title_english, title, org) if value)
                districts = infer_districts(" ".join(location_parts))
                if not districts:
                    districts = infer_districts(title_location)
                location_text = ", ".join(location_parts)
                if not location_text and len(districts) == 1:
                    location_text = DISTRICT_LABELS.get(districts[0], districts[0].title())
                if not location_text and re.search(
                    r"anti[- ]corruption commission|দুর্নীতি দমন কমিশন", org, re.I
                ):
                    location_text = "কর্মস্থল বিজ্ঞপ্তিতে নির্দিষ্ট নয়"

                key = "teletalk-" + job_id
                found[key] = {
                    "id": key,
                    "title": title[:240],
                    "title_en": title_english[:240],
                    "organization": org[:140],
                    "category": "government",
                    "division": infer_division(
                        " ".join(location_parts + [title_location, org, source_url])
                    ),
                    "district": districts[0] if len(districts) == 1 else None,
                    "districts": districts,
                    "location": location_text[:240] if location_text else None,
                    "published_at": published.isoformat() if published else None,
                    "deadline": deadline.isoformat() if deadline else None,
                    "source_name": "Teletalk Alljobs",
                    "source_url": source_url,
                    "official_notice_page": f"https://alljobs.teletalk.com.bd/exam-notices/{job_id}",
                    "job_code": job_id,
                    "vacancy": job.get("vacancy"),
                    "collected_at": datetime.now(timezone.utc).isoformat(),
                }

    total = len(found)
    DEBUG_INFO["teletalk_api"] = {
        "endpoint": endpoint,
        "unique_jobs": total,
        "successful_searches": successful_searches,
        "district_search_terms": list(LOCATION_SEARCH_TERMS),
        "skipped_search_terms": skipped_search_terms,
        "query_errors": query_errors,
    }
    print(
        f"DEBUG API district searches={len(LOCATION_SEARCH_TERMS)} "
        f"successful_searches={successful_searches} "
        f"unique_jobs={total} query_errors={len(query_errors)} "
        f"skipped_search_terms={skipped_search_terms}"
    )
    if successful_searches == 0:
        details = "; ".join(query_errors[:5]) or "no valid Teletalk API response"
        raise requests.RequestException("All Teletalk job searches failed: " + details)
    return total


def collect_live_jobs(found: dict[str, dict], today: date) -> int:
    soup = fetch_soup(JOBS_URL)
    matches = 0
    # The live-jobs result cards expose identifiers such as GJOB15637.
    for text_node in soup.find_all(string=JOB_ID_RE):
        job_id_match = JOB_ID_RE.search(str(text_node))
        if not job_id_match:
            continue
        job_code = job_id_match.group(0).upper()
        card = nearest_card(text_node.parent, job_code)
        card_text = clean(card.get_text(" ", strip=True))
        title = ""
        for node in card.find_all(["h1", "h2", "h3", "h4", "h5", "strong"]):
            candidate = clean(node.get_text(" ", strip=True))
            if candidate and candidate.upper() != job_code and len(candidate) < 180:
                title = candidate
                break
        if not title:
            for node in card.find_all("a", href=True):
                candidate = clean(node.get_text(" ", strip=True))
                if candidate and candidate.lower() not in {"details", "apply", "view details"} and len(candidate) < 180:
                    title = candidate
                    break
        if not title:
            continue

        links = []
        for anchor in card.find_all("a", href=True):
            url = urljoin(JOBS_URL, anchor["href"])
            if same_source(url) and urlparse(url).path not in {"/jobs", "/"}:
                links.append(url)
        source_url = next((u for u in links if "job" in urlparse(u).path.lower()), None)
        if not source_url:
            source_url = JOBS_URL + "&jobid=" + job_code

        org = ""
        for node in card.find_all(["h5", "h6", "small"]):
            candidate = clean(node.get_text(" ", strip=True))
            if candidate and candidate != title and job_code not in candidate and len(candidate) < 140:
                org = candidate
                break

        published = parse_date(card_text)
        key = job_code
        found[key] = {
            "id": key,
            "title": title[:240],
            "organization": org[:140],
            "category": "government",
            "division": infer_division(" ".join((card_text, title, org, source_url))),
            "published_at": published.isoformat() if published else None,
            "deadline": None,
            "source_name": "Teletalk Alljobs",
            "source_url": source_url,
            "job_code": job_code,
            "collected_at": datetime.now(timezone.utc).isoformat(),
        }
        matches += 1
    print(f"DEBUG live_jobs anchors={len(soup.find_all('a', href=True))} matched={matches}")
    return matches


def collect_recruitment_notices(found: dict[str, dict], today: date) -> int:
    soup = fetch_soup(NOTICE_URL)
    cutoff = today - timedelta(days=45)
    matches = 0
    # Search headings first; do not depend on a button's exact label.
    for heading in soup.find_all(["h1", "h2", "h3", "h4", "h5", "strong"]):
        title = clean(heading.get_text(" ", strip=True))
        if not title or not RECRUITMENT.search(title) or EXCLUDE_NOTICE.search(title):
            continue
        card = heading
        for _ in range(7):
            if card.parent is None:
                break
            card = card.parent
            card_text = clean(card.get_text(" ", strip=True))
            if card.find("a", href=True) and len(card_text) > len(title) + 10:
                break
        card_text = clean(card.get_text(" ", strip=True))
        published = parse_date(card_text)
        if published and (published < cutoff or published > today + timedelta(days=1)):
            continue
        links = [
            urljoin(NOTICE_URL, a["href"])
            for a in card.find_all("a", href=True)
            if same_source(urljoin(NOTICE_URL, a["href"]))
            and urlparse(urljoin(NOTICE_URL, a["href"])).path not in {"/general-notices", "/"}
        ]
        if not links:
            continue
        source_url = links[0]
        key = source_url.split("?")[0].rstrip("/")
        org = ""
        for node in card.find_all(["h5", "h6"]):
            candidate = clean(node.get_text(" ", strip=True))
            if candidate and candidate != title and len(candidate) < 140:
                org = candidate
                break
        found[key] = {
            "id": key,
            "title": title[:240],
            "organization": org[:140],
            "category": "government",
            "published_at": published.isoformat() if published else None,
            "deadline": None,
            "source_name": "Teletalk Alljobs",
            "source_url": source_url,
            "collected_at": datetime.now(timezone.utc).isoformat(),
        }
        matches += 1
    print(f"DEBUG notices anchors={len(soup.find_all('a', href=True))} matched={matches}")
    return matches



def collect_bcc_notices(found: dict[str, dict], today: date) -> int:
    """Collect explicit recruitment notices from Bangladesh Computer Council's official portal."""
    response = HTTP_SESSION.get(BCC_HOME, headers={**HEADERS, "Accept": "text/html,application/xhtml+xml"}, timeout=60)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    DEBUG_INFO["bcc_portal"] = {
        "status": response.status_code,
        "html_bytes": len(response.content),
        "anchors": len(soup.find_all("a", href=True)),
        "page_title": clean(soup.title.get_text(" ", strip=True)) if soup.title else None,
        "anchor_samples": [{"text": clean(a.get_text(" ", strip=True))[:100], "href": a.get("href")} for a in soup.find_all("a", href=True)[:30]],
        "script_sources": [x.get("src") for x in soup.find_all("script", src=True)],
    }
    matches = 0
    for anchor in soup.find_all("a", href=True):
        source_url = urljoin(BCC_HOME, anchor["href"])
        if not same_bcc_source(source_url):
            continue
        if source_url.rstrip("/") in {BCC_HOME.rstrip("/"), "https://erecruitment.bcc.gov.bd/exam/home"}:
            continue
        title = clean(anchor.get_text(" ", strip=True))
        context_node = anchor
        context = title
        # The portal often puts the notice title beside a generic "details" link.
        for _ in range(4):
            if context_node.parent is None:
                break
            context_node = context_node.parent
            candidate = clean(context_node.get_text(" ", strip=True))
            if re.search(r"নিয়োগ বিজ্ঞপ্তি|নিয়োগ বিজ্ঞপ্তি|recruitment notice|job circular", candidate, re.I):
                context = candidate
                break
        if not re.search(r"নিয়োগ বিজ্ঞপ্তি|নিয়োগ বিজ্ঞপ্তি|recruitment notice|job circular", context, re.I):
            continue
        if re.search(r"পরীক্ষা|ফলাফল|রেজাল্ট|admit|exam result|internship", context, re.I):
            continue
        # Prefer the Bangla notice wording; strip generic action labels.
        title = re.sub(r"\s*(বিস্তারিত|দেখুন|read more|details)\s*$", "", context, flags=re.I).strip()
        title = title[:240] or context[:240]
        key = "bcc-" + re.sub(r"[^a-zA-Z0-9]+", "-", source_url).strip("-")[-100:]
        published = parse_date(context)
        if published and published > today + timedelta(days=1):
            published = None
        found[key] = {
            "id": key,
            "title": title,
            "organization": "বাংলাদেশ কম্পিউটার কাউন্সিলের ই-রিক্রুটমেন্ট পোর্টাল",
            "category": "government",
            "published_at": published.isoformat() if published else None,
            "deadline": None,
            "source_name": "BCC e-Recruitment",
            "source_url": source_url,
            "collected_at": datetime.now(timezone.utc).isoformat(),
        }
        matches += 1
    print(f"DEBUG BCC portal anchors={len(soup.find_all('a', href=True))} matched={matches}")
    return matches



BRAC_JOBS_URL = "https://careers.brac.net/jobs?job_search=Brac"
BRAC_HOST = "careers.brac.net"


def same_brac_source(url: str) -> bool:
    """Accept only HTTPS job-detail URLs on BRAC's official careers host."""
    try:
        parsed = urlparse(url)
        return (
            parsed.scheme == "https"
            and parsed.hostname == BRAC_HOST
            and not parsed.username
            and not parsed.password
            and parsed.port in (None, 443)
            and parsed.path.startswith("/jobs/")
        )
    except ValueError:
        return False


def parse_english_date(value: str):
    """Parse explicit English dates shown by an employer career page."""
    value = clean(str(value or ""))
    for pattern in ("%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(value, pattern).date()
        except ValueError:
            continue
    return None


def normalize_brac_location(value: str):
    """Map BRAC's explicit Head Office label to its verified Dhaka headquarters."""
    location = clean(str(value or ""))
    if re.search(r"\b(?:BRAC\s+)?Head\s+Office\b", location, re.I):
        return "Head Office, Dhaka"
    return location or None


def collect_brac_jobs(found: dict[str, dict], today: date) -> int:
    """Collect active vacancies from BRAC's official careers listing."""
    # BRAC's careers page may return a JS-oriented shell to bot-like user agents.
    # Try the indexed listing first, then a keyword-search fallback, without bypassing TLS.
    listing_urls = (
        BRAC_JOBS_URL,
        "https://careers.brac.net/jobs?job_search=2026",
    )
    response = None
    soup = None
    attempts = []
    browser_headers = {
        **HEADERS,
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Referer": "https://careers.brac.net/",
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "en-US,en;q=0.9,bn;q=0.8",
    }
    for listing_url in listing_urls:
        candidate_response = requests.get(
            listing_url, headers=browser_headers, timeout=40
        )
        candidate_response.raise_for_status()
        candidate_soup = BeautifulSoup(candidate_response.text, "html.parser")
        anchor_count = len(candidate_soup.find_all("a", href=True))
        script_sources = [
            urljoin(listing_url, script.get("src"))
            for script in candidate_soup.find_all("script", src=True)
        ]
        form_actions = [
            urljoin(listing_url, form.get("action") or listing_url)
            for form in candidate_soup.find_all("form")
        ]
        js_candidates = []
        # BRAC's Next.js listing is rendered client-side. Inspect its own
        # first-party chunks for documented API routes before attempting any API.
        for script_url in script_sources[:12]:
            try:
                script_response = requests.get(
                    script_url,
                    headers={**browser_headers, "Accept": "*/*"},
                    timeout=8,
                )
                script_response.raise_for_status()
                script_text = script_response.text
            except requests.RequestException:
                continue
            for match in re.finditer(
                r"""(?i)(?:https?://[^"'\s<>]+|["'](?:/|\\.\\./)[^"'\s<>]*(?:api|job)[^"'\s<>]*["'])""",
                script_text,
            ):
                candidate = match.group(0).strip(chr(34) + chr(39) + " ")
                if re.search(r"api|jobs?", candidate, re.I) and candidate not in js_candidates:
                    js_candidates.append(candidate[:300])
            if len(js_candidates) >= 40:
                break
        attempts.append({
            "url": listing_url,
            "status": candidate_response.status_code,
            "html_bytes": len(candidate_response.content),
            "anchors": anchor_count,
            "script_sources": script_sources[:20],
            "form_actions": form_actions[:10],
            "js_api_candidates": js_candidates[:40],
        })
        response, soup = candidate_response, candidate_soup
        has_job_links = any(
            same_brac_source(urljoin(listing_url, anchor.get("href", "")))
            for anchor in candidate_soup.find_all("a", href=True)
        )
        if has_job_links:
            break
    # The live BRAC listing is a Next.js page. Its HTML shell may have navigation
    # links but no vacancies, so render it in a real browser as a safe fallback.
    has_job_links = bool(soup and any(
        same_brac_source(urljoin(BRAC_JOBS_URL, anchor.get("href", "")))
        for anchor in soup.find_all("a", href=True)
    ))
    if not has_job_links:
        try:
            rendered_html, rendered_url = render_official_page(
                BRAC_JOBS_URL, {BRAC_HOST}, load_more_text="Load more"
            )
            rendered_soup = BeautifulSoup(rendered_html, "html.parser")
            rendered_links = [
                anchor for anchor in rendered_soup.find_all("a", href=True)
                if same_brac_source(urljoin(rendered_url, anchor.get("href", "")))
            ]
            attempts.append({
                "url": rendered_url,
                "rendered_with_browser": True,
                "anchors": len(rendered_soup.find_all("a", href=True)),
                "job_links": len(rendered_links),
            })
            if rendered_links:
                soup = rendered_soup
        except Exception as exc:
            attempts.append({"rendered_with_browser": True, "browser_error": f"{type(exc).__name__}: {exc}"})
    if not soup:
        raise RuntimeError("BRAC careers page returned no readable HTML")
    # Emit compact diagnostics so the next scheduled run reveals which
    # first-party BRAC routes the official page itself references.
    print("DEBUG BRAC scripts=" + json.dumps(attempts[-1].get("script_sources", [])[:12]))
    print("DEBUG BRAC route_candidates=" + json.dumps(attempts[-1].get("js_api_candidates", [])[:40]))
    matches = 0
    seen = set()
    for anchor in soup.find_all("a", href=True):
        source_url = urljoin(BRAC_JOBS_URL, anchor["href"])
        if not same_brac_source(source_url):
            continue
        source_url = source_url.split("#", 1)[0]
        if source_url in seen:
            continue
        seen.add(source_url)
        title = clean(anchor.get_text(" ", strip=True))
        if not title or len(title) < 3 or len(title) > 240:
            continue

        row = anchor.find_parent("tr")
        context_node = row or anchor
        if row:
            cells = [clean(cell.get_text(" ", strip=True)) for cell in row.find_all(["td", "th"])]
        else:
            cells = []
            for _ in range(5):
                if context_node.parent is None:
                    break
                context_node = context_node.parent
                candidate = clean(context_node.get_text(" ", strip=True))
                if title in candidate and len(candidate) < 1200:
                    cells = [candidate]
                    break
        context = clean(context_node.get_text(" ", strip=True))
        if not context:
            context = title

        deadline = None
        for value in cells[2:] + [context]:
            match = re.search(
                r"(?:Last Date of Application|Deadline|Apply by)?\s*:?\s*"
                r"([A-Za-z]{3,9}\s+\d{1,2},\s+20\d{2})",
                value,
                re.I,
            )
            if match:
                deadline = parse_english_date(match.group(1))
                if deadline:
                    break
        if deadline and deadline < today:
            continue

        location = cells[1] if len(cells) > 1 else ""
        location = normalize_brac_location(location)
        published = None
        published_match = re.search(
            r"Date Posted\s*:?\s*([A-Za-z]{3,9}\s+\d{1,2},\s+20\d{2})",
            context,
            re.I,
        )
        if published_match:
            published = parse_english_date(published_match.group(1))
            if published and published > today:
                published = None

        key = "brac-" + re.sub(r"[^a-zA-Z0-9]+", "-", source_url.rstrip("/").split("/")[-1]).strip("-")
        if not key or key == "brac-":
            continue
        found[key] = {
            "id": key,
            "title": title[:240],
            "organization": "BRAC",
            "category": "private",
            "division": infer_division(location),
            "published_at": published.isoformat() if published else None,
            "deadline": deadline.isoformat() if deadline else None,
            "source_name": "BRAC Careers (official)",
            "source_url": source_url,
            "location": location[:240],
            "collected_at": datetime.now(timezone.utc).isoformat(),
        }
        matches += 1

    DEBUG_INFO["brac_careers"] = {
        "status": response.status_code if response else None,
        "anchors": len(soup.find_all("a", href=True)) if soup else 0,
        "matched_active_jobs": matches,
        "attempts": attempts,
    }
    print(f"DEBUG BRAC careers anchors={len(soup.find_all('a', href=True))} matched={matches}")
    return matches


PULSETECH_CAREERS_URL = "https://pulsetechltd.com/careers/"
PULSETECH_CAREERS_FALLBACK_URL = "https://www.pulsetechltd.com/careers/"
RSC_CAREERS_URL = "https://rsc-bd.org/career/"


def same_employer_job_url(url: str, host: str, path_prefix: str) -> bool:
    """Strict HTTPS host/path allowlist for employer career pages."""
    try:
        parsed = urlparse(url)
        return (
            parsed.scheme == "https"
            and (parsed.hostname or "").lower().rstrip(".") == host
            and not parsed.username
            and not parsed.password
            and parsed.port in (None, 443)
            and parsed.path.startswith(path_prefix)
        )
    except ValueError:
        return False


def collect_pulsetech_jobs(found: dict[str, dict], today: date) -> int:
    """Collect jobs directly from PulseTech's public official careers page."""
    response = None
    page_url = PULSETECH_CAREERS_URL
    request_errors = []
    for careers_url in (PULSETECH_CAREERS_URL, PULSETECH_CAREERS_FALLBACK_URL):
        try:
            candidate_response = requests.get(
                careers_url,
                headers={**HEADERS, "Accept": "text/html,application/xhtml+xml"},
                timeout=40,
            )
            candidate_response.raise_for_status()
            response = candidate_response
            page_url = getattr(candidate_response, "url", None) or careers_url
            break
        except requests.RequestException as exc:
            request_errors.append(exc)
    if response is None:
        raise request_errors[-1] if request_errors else RuntimeError("PulseTech careers page unavailable")

    soup = BeautifulSoup(response.text, "html.parser")
    matches = 0
    seen = set()
    for anchor in soup.find_all("a", href=True):
        source_url = urljoin(page_url, anchor["href"]).split("#", 1)[0]
        if not (
            same_employer_job_url(source_url, "pulsetechltd.com", "/careers/")
            or same_employer_job_url(source_url, "www.pulsetechltd.com", "/careers/")
        ):
            continue
        if source_url.rstrip("/") in {
            PULSETECH_CAREERS_URL.rstrip("/"),
            PULSETECH_CAREERS_FALLBACK_URL.rstrip("/"),
        } or source_url in seen:
            continue
        seen.add(source_url)
        title = clean(anchor.get_text(" ", strip=True))
        if not title or len(title) < 3 or len(title) > 180:
            continue
        # Only accept individual role-detail pages, never apply buttons or generic navigation.
        path_parts = [part for part in urlparse(source_url).path.split("/") if part]
        if len(path_parts) < 3 or any(part.lower() in {"apply", "application", "submit"} for part in path_parts[2:]):
            continue
        if title.lower().strip() in {"apply", "apply now", "view details", "quick look", "read more"}:
            continue
        node = anchor
        context = title
        for _ in range(7):
            if node.parent is None:
                break
            node = node.parent
            candidate = clean(node.get_text(" ", strip=True))
            if title in candidate and len(candidate) <= 1800:
                context = candidate
                if re.search(
                    r"(?:\d{1,2}\s+[A-Za-z]{3,9}\s+20\d{2}|[A-Za-z]{3,9}\s+\d{1,2},?\s+20\d{2})",
                    candidate,
                    re.I,
                ):
                    break
        deadline = None
        deadline_match = re.search(
            r"(?:Closes at the end of|Apply by|Deadline|Closing date)\s*(?:of)?\s*"
            r"(\d{1,2}\s+[A-Za-z]{3,9}\s+20\d{2}|[A-Za-z]{3,9}\s+\d{1,2},?\s+20\d{2})",
            context,
            re.I,
        )
        if not deadline_match:
            deadline_match = re.search(
                r"(\d{1,2}\s+[A-Za-z]{3,9}\s+20\d{2}|[A-Za-z]{3,9}\s+\d{1,2},?\s+20\d{2})",
                context,
                re.I,
            )
        if deadline_match:
            raw_date = deadline_match.group(1)
            deadline = parse_english_date(raw_date) or parse_english_date(
                re.sub(r"^(\d{1,2})\s+([A-Za-z]+)\s+(20\d{2})$", r"\2 \1, \3", raw_date)
            )
        if deadline and deadline < today:
            continue
        location_match = re.search(
            r"(Head Office,\s*Dhaka|Anywhere in Bangladesh|Anywhere in Dhaka|Dhaka|Chattogram|Chittagong|Sylhet|Rajshahi|Khulna|Barishal|Rangpur|Mymensingh)",
            context,
            re.I,
        )
        location = location_match.group(1) if location_match else ""
        key = "pulsetech-" + re.sub(r"[^a-zA-Z0-9]+", "-", path_parts[-1]).strip("-")
        if not key or key == "pulsetech-":
            continue
        found[key] = {
            "id": key,
            "title": title[:240],
            "organization": "PulseTech",
            "category": "private",
            "division": infer_division(location),
            "published_at": None,
            "deadline": deadline.isoformat() if deadline else None,
            "source_name": "PulseTech Careers (official)",
            "source_url": source_url,
            "location": location[:240],
            "collected_at": datetime.now(timezone.utc).isoformat(),
        }
        matches += 1
    DEBUG_INFO["pulsetech_careers"] = {
        "status": response.status_code,
        "anchors": len(soup.find_all("a", href=True)),
        "matched_active_jobs": matches,
    }
    print(f"DEBUG PulseTech careers anchors={len(soup.find_all('a', href=True))} matched={matches}")
    return matches


def same_rsc_job_url(url: str) -> bool:
    """Accept only individual career-detail URLs under RSC's official career path."""
    return (
        same_employer_job_url(url, "rsc-bd.org", "/career/")
        or same_employer_job_url(url, "www.rsc-bd.org", "/career/")
    ) and urlparse(url).path.rstrip("/") != "/career"


def same_rsc_listing_url(url: str) -> bool:
    """Accept the official RSC careers list itself when a row has no detail link."""
    try:
        parsed = urlparse(url)
        return (
            parsed.scheme == "https"
            and (parsed.hostname or "").lower().rstrip(".") in {"rsc-bd.org", "www.rsc-bd.org"}
            and parsed.port in (None, 443)
            and parsed.path.rstrip("/") == "/career"
            and not parsed.username
            and not parsed.password
        )
    except ValueError:
        return False


def parse_rsc_deadline(value: str):
    """Parse explicit deadline values from RSC's official vacancy table."""
    raw = clean(str(value or "")).replace("\u00a0", " ")
    parsed = parse_english_date(raw)
    if parsed:
        return parsed
    match = re.search(r"\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})\b", raw)
    if match:
        try:
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            return None
    match = re.search(r"\b(\d{1,2})[-/ ]+([A-Za-z]{3,9})[,/ -]+(20\d{2})\b", raw)
    if match:
        for month_format in ("%B", "%b"):
            try:
                month = datetime.strptime(match.group(2), month_format).month
                return date(int(match.group(3)), month, int(match.group(1)))
            except ValueError:
                continue
    return None


def parse_rsc_career_table(soup: BeautifulSoup, today: date) -> list[dict]:
    """Read only rows beneath the official Job Title / Location / Deadline headers."""
    vacancies = []
    seen = set()
    for table in soup.find_all("table"):
        table_rows = table.find_all("tr")
        if len(table_rows) < 2:
            continue
        header_position = None
        headers = []
        for position, row in enumerate(table_rows[:-1]):
            row_headers = [clean(cell.get_text(" ", strip=True)).lower() for cell in row.find_all(["th", "td"], recursive=False)]
            if (
                any("job title" in value for value in row_headers)
                and any("location" in value for value in row_headers)
                and any("deadline" in value for value in row_headers)
            ):
                header_position, headers = position, row_headers
                break
        if header_position is None:
            continue
        title_index = next(i for i, value in enumerate(headers) if "job title" in value)
        location_index = next(i for i, value in enumerate(headers) if "location" in value)
        deadline_index = next(i for i, value in enumerate(headers) if "deadline" in value)
        for row in table_rows[header_position + 1:]:
            row_cells = row.find_all(["td", "th"], recursive=False)
            cells = [clean(cell.get_text(" ", strip=True)) for cell in row_cells]
            required_index = max(title_index, location_index, deadline_index)
            if len(cells) <= required_index:
                continue
            title = cells[title_index]
            location = cells[location_index]
            deadline = parse_rsc_deadline(cells[deadline_index])
            if not title or len(title) < 3 or len(title) > 240 or not deadline or deadline < today:
                continue
            detail_url = None
            for anchor in row_cells[title_index].find_all("a", href=True):
                candidate_url = urljoin(RSC_CAREERS_URL, anchor["href"]).split("#", 1)[0]
                if same_rsc_job_url(candidate_url):
                    detail_url = candidate_url
                    break
            source_url = detail_url or RSC_CAREERS_URL
            identity = (title.casefold(), location.casefold(), deadline.isoformat())
            if identity in seen:
                continue
            seen.add(identity)
            if detail_url:
                slug = urlparse(detail_url).path.rstrip("/").split("/")[-1]
            else:
                slug = re.sub(r"[^a-zA-Z0-9]+", "-", title.lower()).strip("-")
                if not slug:
                    slug = f"vacancy-{deadline.isoformat()}-{len(vacancies) + 1}"
            vacancies.append({
                "id": "rsc-" + slug[:110],
                "title": title[:240],
                "organization": "RMG Sustainability Council (RSC)",
                "category": "private",
                "division": infer_division(location),
                "published_at": None,
                "deadline": deadline.isoformat(),
                "source_name": "RSC Careers (official)",
                "source_url": source_url,
                "location": location[:240],
                "collected_at": datetime.now(timezone.utc).isoformat(),
            })
    # Some versions of the official RSC page render the same three-column
    # vacancy list as heading/text blocks rather than a semantic HTML table.
    # Parse only values immediately following the exact Job Title/Location/Deadline
    # header sequence; this avoids interpreting navigation links as vacancies.
    if not vacancies:
        text_lines = [clean(str(value)) for value in soup.stripped_strings]
        header_at = None
        for position in range(max(0, len(text_lines) - 2)):
            if (
                text_lines[position].casefold() == "job title"
                and text_lines[position + 1].casefold() == "location"
                and text_lines[position + 2].casefold() == "deadline"
            ):
                header_at = position + 3
                break
        if header_at is not None:
            cursor = header_at
            row_number = 0
            while cursor + 2 < len(text_lines):
                title, location, raw_deadline = text_lines[cursor:cursor + 3]
                deadline = parse_rsc_deadline(raw_deadline)
                if (
                    not title
                    or title.casefold() in {"life at rsc", "career areas", "growth programmes", "why work at rsc", "benefits"}
                    or not deadline
                ):
                    break
                if deadline >= today and 3 <= len(title) <= 240:
                    matching_link = next(
                        (
                            anchor for anchor in soup.find_all("a", href=True)
                            if clean(anchor.get_text(" ", strip=True)).casefold() == title.casefold()
                            and same_rsc_job_url(urljoin(RSC_CAREERS_URL, anchor["href"]))
                        ),
                        None,
                    )
                    detail_url = (
                        urljoin(RSC_CAREERS_URL, matching_link["href"]).split("#", 1)[0]
                        if matching_link else None
                    )
                    row_number += 1
                    slug = (
                        urlparse(detail_url).path.rstrip("/").split("/")[-1]
                        if detail_url else
                        re.sub(r"[^a-zA-Z0-9]+", "-", title.lower()).strip("-")
                    )
                    if not slug:
                        slug = f"vacancy-{deadline.isoformat()}-{row_number}"
                    identity = (title.casefold(), location.casefold(), deadline.isoformat())
                    if identity not in seen:
                        seen.add(identity)
                        vacancies.append({
                            "id": "rsc-" + slug[:110],
                            "title": title[:240],
                            "organization": "RMG Sustainability Council (RSC)",
                            "category": "private",
                            "division": infer_division(location),
                            "published_at": None,
                            "deadline": deadline.isoformat(),
                            "source_name": "RSC Careers (official)",
                            "source_url": detail_url or RSC_CAREERS_URL,
                            "location": location[:240],
                            "collected_at": datetime.now(timezone.utc).isoformat(),
                        })
                cursor += 3
    return vacancies


def collect_rsc_jobs(found: dict[str, dict], today: date) -> int:
    """Collect active vacancies only from RSC's official job table."""
    response = None
    last_error = None
    # Try both official hostnames with standard TLS verification.
    for careers_url in (RSC_CAREERS_URL, "https://www.rsc-bd.org/career/"):
        try:
            candidate = requests.get(
                careers_url,
                headers={**HEADERS, "Accept": "text/html,application/xhtml+xml"},
                timeout=40,
            )
            candidate.raise_for_status()
            final_url = getattr(candidate, "url", careers_url)
            final_host = (urlparse(final_url).hostname or "").lower().rstrip(".")
            if final_host not in {"rsc-bd.org", "www.rsc-bd.org"}:
                raise ValueError("RSC careers redirected outside the official host")
            response = candidate
            break
        except requests.RequestException as exc:
            last_error = exc

    soup = BeautifulSoup(response.text, "html.parser") if response else None
    vacancies = parse_rsc_career_table(soup, today) if soup else []
    browser_used = False
    if not vacancies:
        # Retry a browser-rendered page if TLS/network or client-side rendering
        # prevents requests from seeing the vacancy table. TLS checks remain on.
        try:
            rendered_html, rendered_url = render_official_page(
                RSC_CAREERS_URL, {"rsc-bd.org", "www.rsc-bd.org"}
            )
            rendered_soup = BeautifulSoup(rendered_html, "html.parser")
            vacancies = parse_rsc_career_table(rendered_soup, today)
            if vacancies:
                soup = rendered_soup
                browser_used = True
        except Exception as exc:
            DEBUG_INFO["rsc_browser_fallback"] = {"error": f"{type(exc).__name__}: {exc}"}

    if not vacancies:
        if last_error and soup is None:
            raise last_error
        DEBUG_INFO["rsc_careers"] = {
            "status": response.status_code if response else None,
            "tables": len(soup.find_all("table")) if soup else 0,
            "matched_active_jobs": 0,
            "browser_rendered": browser_used,
        }
        print("DEBUG RSC careers: no active rows matched the official job table.")
        return 0

    for vacancy in vacancies:
        found[vacancy["id"]] = vacancy

    DEBUG_INFO["rsc_careers"] = {
        "status": response.status_code if response else 200,
        "tables": len(soup.find_all("table")) if soup else 0,
        "matched_active_jobs": len(vacancies),
        "browser_rendered": browser_used,
    }
    print(f"DEBUG RSC careers tables={len(soup.find_all('table')) if soup else 0} matched={len(vacancies)}")
    return len(vacancies)

BPSC_PAGES = {
    # The PSC Exam register is the authoritative feed for exam schedules,
    # admit cards, seat plans and results; the other pages cover circulars/notices.
    "psc-exams": "https://bpsc.gov.bd/pages/psc-exams",
    "notification-circulars": "https://bpsc.gov.bd/pages/notification-circulars",
    "notices": "https://bpsc.gov.bd/pages/notices",
}
UPDATES_OUTPUT = Path("updates.json")
EXAM_RESULT_TERMS = re.compile(r"পরীক্ষা|ফলাফল|রেজাল্ট|প্রবেশপত্র|আসন বিন্যাস|সময়সূচি|সময়সূচি|লিখিত|মৌখিক|ব্যবহারিক|exam|result|admit card|seat plan|viva|schedule", re.I)


def clean_bpsc_title(value: str) -> str:
    """Remove a table serial only when it is separated from the notice title."""
    title = clean(str(value or ""))
    return re.sub(r"^\d+[.)]?\s+", "", title).strip()


def parse_bpsc_date(value: str):
    text = str(value or "").translate(BANGLA_DIGITS)
    match = re.search(r"(?<!\d)(\d{1,2})[-/.](\d{1,2})[-/.](20\d{2})(?!\d)", text)
    if not match:
        return None
    try:
        return date(int(match.group(3)), int(match.group(2)), int(match.group(1)))
    except ValueError:
        return None


def collect_bpsc_updates(today: date) -> list[dict]:
    """Collect only explicit exam/result notices from official BPSC listing pages."""
    updates: dict[str, dict] = {}
    diagnostics = {}
    for page_key, page_url in BPSC_PAGES.items():
        response = HTTP_SESSION.get(page_url, headers=HEADERS, timeout=60)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        rows = soup.find_all("tr")
        diagnostics[page_key] = {"status": response.status_code, "rows": len(rows)}
        for row in rows:
            row_text = clean(row.get_text(" ", strip=True))
            if not row_text or not EXAM_RESULT_TERMS.search(row_text):
                continue
            anchor = next((a for a in row.find_all("a", href=True)
                           if urlparse(urljoin(page_url, a["href"])).netloc.lower() in {"bpsc.gov.bd", "www.bpsc.gov.bd"}
                           and not a["href"].strip().startswith("#")), None)
            if not anchor:
                continue
            source_url = urljoin(page_url, anchor["href"])
            if not source_url.startswith("https://"):
                continue
            cells = row.find_all(["td", "th"])
            title = clean(cells[1].get_text(" ", strip=True)) if len(cells) > 1 else row_text
            title = clean_bpsc_title(title)
            if len(title) < 8:
                continue
            # Ignore administrative leave/transfer notices even if they contain the word notice.
            if re.search(r"ছুটি|অবমুক্তি|যোগদান|leave|transfer", title, re.I):
                continue
            published = parse_bpsc_date(row_text)
            if published and (published > today + timedelta(days=1) or published < today - timedelta(days=180)):
                continue
            if re.search(r"কার্যবিবরণী|সভা|meeting minutes", title, re.I):
                continue
            category = "result" if re.search(r"ফলাফল|রেজাল্ট|result", title, re.I) else "exam"
            key = "bpsc-" + re.sub(r"[^a-zA-Z0-9]+", "-", source_url).strip("-")[-110:]
            updates[key] = {
                "id": key, "title": title[:260], "category": category,
                "published_at": published.isoformat() if published else None,
                "source_name": "বাংলাদেশ সরকারি কর্ম কমিশন (BPSC)",
                "source_url": source_url,
            }
    DEBUG_INFO["bpsc_updates"] = diagnostics
    return sorted(updates.values(), key=lambda item: item.get("published_at") or "", reverse=True)[:100]


def previous_job_is_current(item: dict, today: date, max_age_days: int = 14) -> bool:
    """Keep previously verified jobs during temporary source outages, but never past expiry."""
    deadline_raw = str(item.get("deadline") or "").strip()
    if deadline_raw:
        try:
            return date.fromisoformat(deadline_raw[:10]) >= today
        except ValueError:
            return False

    seen_raw = item.get("collected_at") or item.get("first_seen")
    if not seen_raw:
        return False
    try:
        seen = datetime.fromisoformat(str(seen_raw).replace("Z", "+00:00"))
        if seen.tzinfo is None:
            seen = seen.replace(tzinfo=timezone.utc)
        return today - seen.astimezone(timezone.utc).date() <= timedelta(days=max_age_days)
    except (TypeError, ValueError):
        return False


def teletalk_has_query_errors(diagnostics: dict) -> bool:
    """Detect partial Teletalk API failures as well as complete endpoint outages."""
    api_diagnostics = diagnostics.get("teletalk_api") if isinstance(diagnostics, dict) else None
    if not isinstance(api_diagnostics, dict):
        return False
    query_errors = api_diagnostics.get("query_errors")
    return isinstance(query_errors, list) and bool(query_errors)


def current_previous_jobs(previous: list[dict], today: date) -> dict[str, dict]:
    """Return only still-current previous records during a complete source outage."""
    return {
        item["id"]: dict(item)
        for item in previous
        if item.get("id") and previous_job_is_current(item, today)
    }


def preserve_unseen_active_private_jobs(
    found: dict[str, dict], previous: list[dict], today: date
) -> int:
    """Do not erase active employer vacancies just because a careers page is temporarily empty."""
    preserved = 0
    for item in previous:
        job_id = item.get("id")
        if (
            not job_id
            or job_id in found
            or item.get("category") != "private"
            or (
                item.get("source_name") == "RSC Careers (official)"
                and not (
                    same_rsc_job_url(str(item.get("source_url") or ""))
                    or same_rsc_listing_url(str(item.get("source_url") or ""))
                )
            )
            or not previous_job_is_current(item, today)
        ):
            continue
        found[job_id] = dict(item)
        preserved += 1
    return preserved


def preserve_unseen_active_teletalk_jobs(
    found: dict[str, dict], previous: list[dict], today: date
) -> int:
    """Keep verified Teletalk government vacancies during a temporary feed outage."""
    preserved = 0
    for item in previous:
        job_id = item.get("id")
        if (
            not job_id
            or job_id in found
            or item.get("category") != "government"
            or item.get("source_name") != "Teletalk Alljobs"
            or not same_source(str(item.get("source_url") or ""))
            or not previous_job_is_current(item, today)
        ):
            continue
        found[job_id] = dict(item)
        preserved += 1
    return preserved


FAKIR_CAREERS_URL = "https://career.fakirgroup.com/"


def same_fakir_job_url(url: str) -> bool:
    """Accept only Fakir Group's HTTPS job-description pages with numeric IDs."""
    try:
        parsed = urlparse(url)
        if (
            parsed.scheme != "https"
            or (parsed.hostname or "").lower().rstrip(".") != "career.fakirgroup.com"
            or parsed.username
            or parsed.password
            or parsed.port not in (None, 443)
            or parsed.path.rstrip("/") != "/job_description.php"
        ):
            return False
        query = parse_qs(parsed.query, keep_blank_values=True)
        return any(
            re.fullmatch(r"""['"]?\d+['"]?""", value.strip())
            for value in query.get("id", [])
        )
    except ValueError:
        return False


def parse_fakir_date(value: str):
    """Parse dates shown on Fakir Group career pages, without guessing."""
    raw = clean(str(value or "")).replace(",", " ")
    numeric = re.search(r"\b(\d{1,2})[-/](\d{1,2})[-/](20\d{2})\b", raw)
    if numeric:
        try:
            return date(int(numeric.group(3)), int(numeric.group(2)), int(numeric.group(1)))
        except ValueError:
            return None
    match = re.search(
        r"\b(\d{1,2})[-/ ]+([A-Za-z]{3,9})[-/ ]+(20\d{2})\b",
        raw,
        re.I,
    )
    if not match:
        return None
    for month_format in ("%b", "%B"):
        try:
            month = datetime.strptime(match.group(2), month_format).month
            return date(int(match.group(3)), month, int(match.group(1)))
        except ValueError:
            continue
    return None


def parse_fakir_listing(soup: BeautifulSoup, today: date) -> list[dict]:
    """Read vacancy cards from Fakir Group's official hiring page."""
    jobs = []
    seen = set()
    ignored_titles = {"job details", "apply", "apply now", "view details", "read more"}
    for anchor in soup.find_all("a", href=True):
        source_url = urljoin(FAKIR_CAREERS_URL, anchor["href"]).split("#", 1)[0]
        if not same_fakir_job_url(source_url) or source_url in seen:
            continue
        title = clean(anchor.get_text(" ", strip=True))
        if not title or title.casefold() in ignored_titles or not 3 <= len(title) <= 240:
            continue

        context_node = anchor
        context = title
        for _ in range(8):
            if context_node.parent is None:
                break
            context_node = context_node.parent
            candidate = clean(context_node.get_text(" ", strip=True))
            if re.search(r"\bLast\s*Date\b", candidate, re.I) and title.casefold() in candidate.casefold():
                context = candidate
                break

        deadline_match = re.search(
            r"\bLast\s*Date\s*:?\s*(\d{1,2}[-/ ]+[A-Za-z0-9]{1,9}[-/ ]+20\d{2})",
            context,
            re.I,
        )
        deadline = parse_fakir_date(deadline_match.group(1)) if deadline_match else None
        if deadline_match and not deadline:
            continue
        if deadline and deadline < today:
            continue
        organization_match = re.search(r"Fakir\s+Knitwears\s+Ltd\.?", context, re.I)
        if not organization_match:
            continue

        query = parse_qs(urlparse(source_url).query, keep_blank_values=True)
        job_id = next(
            (value.strip().strip("'\"") for value in query.get("id", []) if value.strip().strip("'\"").isdigit()),
            "",
        )
        if not job_id:
            continue
        seen.add(source_url)
        jobs.append({
            "id": "fakir-" + job_id,
            "title": title[:240],
            "organization": "Fakir Knitwears Ltd.",
            "category": "private",
            "division": None,
            "published_at": None,
            "deadline": deadline.isoformat() if deadline else None,
            "source_name": "Fakir Group Careers (official)",
            "source_url": source_url,
            "location": None,
            "collected_at": datetime.now(timezone.utc).isoformat(),
        })
    return jobs


def fakir_detail_value(soup: BeautifulSoup, label: str):
    """Return the text immediately following an exact label on a job detail page."""
    lines = [clean(str(value)) for value in soup.stripped_strings]
    wanted = label.casefold()
    for index, value in enumerate(lines[:-1]):
        if value.rstrip(":").casefold() == wanted:
            candidate = lines[index + 1]
            if candidate and candidate.casefold() not in {
                "job overview", "job description", "additional requirements"
            }:
                return candidate
    return None


def collect_fakirgroup_jobs(found: dict[str, dict], today: date) -> int:
    """Collect open Fakir Group vacancies from its official career portal."""
    response = HTTP_SESSION.get(
        FAKIR_CAREERS_URL,
        headers={**HEADERS, "Accept": "text/html,application/xhtml+xml"},
        timeout=40,
    )
    response.raise_for_status()
    final_url = getattr(response, "url", FAKIR_CAREERS_URL)
    if (urlparse(final_url).hostname or "").lower().rstrip(".") != "career.fakirgroup.com":
        raise ValueError("Fakir Group careers page redirected outside the official host")

    soup = BeautifulSoup(response.text, "html.parser")
    vacancies = parse_fakir_listing(soup, today)
    detail_errors = []
    for vacancy in vacancies:
        try:
            detail_response = HTTP_SESSION.get(
                vacancy["source_url"],
                headers={**HEADERS, "Accept": "text/html,application/xhtml+xml"},
                timeout=30,
            )
            detail_response.raise_for_status()
            detail_url = getattr(detail_response, "url", vacancy["source_url"])
            if not same_fakir_job_url(detail_url):
                raise ValueError("Fakir job detail redirected outside the official job page")
            detail_soup = BeautifulSoup(detail_response.text, "html.parser")
            location = fakir_detail_value(detail_soup, "Location")
            posted_raw = fakir_detail_value(detail_soup, "Date Posted")
            posted = parse_fakir_date(posted_raw) if posted_raw else None
            vacancy["location"] = location[:240] if location else None
            vacancy["division"] = infer_division(location or "")
            vacancy["published_at"] = posted.isoformat() if posted and posted <= today else None
        except Exception as exc:
            detail_errors.append(f"{vacancy['id']}: {type(exc).__name__}: {exc}")
    DEBUG_INFO["fakir_group_careers"] = {
        "status": response.status_code,
        "listing_anchors": len(soup.find_all("a", href=True)),
        "matched_active_jobs": len(vacancies),
        "detail_errors": detail_errors,
    }
    for vacancy in vacancies:
        found[vacancy["id"]] = vacancy
    print(
        f"DEBUG Fakir Group careers anchors={len(soup.find_all('a', href=True))} "
        f"matched={len(vacancies)} detail_errors={len(detail_errors)}"
    )
    return len(vacancies)


ANF_CAREERS_URL = "https://anfintbd.com/careers/"


def same_anf_job_url(url: str) -> bool:
    """Accept only ANF International job pages on its official HTTPS careers path."""
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        if (
            parsed.scheme != "https"
            or host not in {"anfintbd.com", "www.anfintbd.com"}
            or parsed.username
            or parsed.password
            or parsed.port not in (None, 443)
            or parsed.path.rstrip("/") != "/careers"
        ):
            return False
        query = parse_qs(parsed.query, keep_blank_values=True)
        return any(
            value.strip().isdigit()
            for value in query.get("anf_job", [])
        )
    except ValueError:
        return False


def parse_anf_job_detail(soup: BeautifulSoup, source_url: str, today: date) -> dict | None:
    """Extract a role only when the official detail page has a clear title and deadline."""
    lines = [clean(str(value)) for value in soup.stripped_strings]
    title = None
    title_index = None
    for index, value in enumerate(lines):
        match = re.match(r"^Apply\s+for\s+(.+)$", value, re.I)
        if match:
            title = clean(match.group(1))
            title_index = index
            break
    if not title:
        for heading in soup.find_all(["h1", "h2", "h3", "h4", "h5"]):
            value = clean(heading.get_text(" ", strip=True))
            match = re.match(r"^Apply\s+for\s+(.+)$", value, re.I)
            if match:
                title = clean(match.group(1))
                title_index = next(
                    (i for i, line in enumerate(lines) if line == value), None
                )
                break
    if not title or not 3 <= len(title) <= 240:
        return None

    deadline = None
    deadline_index = None
    for index, value in enumerate(lines):
        match = re.search(
            r"(?:Application\s+Deadline|আবেদনের\s*শেষ\s*তারিখ)\s*:?\s*"
            r"((?:20\d{2}[-/]\d{1,2}[-/]\d{1,2})|(?:\d{1,2}[-/]\d{1,2}[-/]\d{4}))",
            value,
            re.I,
        )
        if match:
            deadline = parse_date(match.group(1))
            deadline_index = index
            break
    if not deadline or deadline < today:
        return None

    location = None
    if title_index is not None:
        # The ANF detail template puts the work area immediately below the title.
        for candidate in lines[title_index + 1:(deadline_index if deadline_index is not None else title_index + 5)]:
            value = clean(candidate)
            if not value or re.match(r"^(application deadline|আবেদনের শেষ তারিখ)\b", value, re.I):
                continue
            if value.casefold() in {"careers", "anf international & anf agro bd"}:
                continue
            location = value
            break
    if not location:
        for index, value in enumerate(lines[:-1]):
            if value.casefold().rstrip(":") in {"location", "কর্মস্থল"}:
                location = lines[index + 1]
                break

    query = parse_qs(urlparse(source_url).query, keep_blank_values=True)
    job_id = next(
        (value.strip() for value in query.get("anf_job", []) if value.strip().isdigit()),
        "",
    )
    if not job_id:
        return None
    return {
        "id": "anf-" + job_id,
        "title": title[:240],
        "organization": "ANF International & ANF Agro BD",
        "category": "private",
        "division": infer_division(location or ""),
        "published_at": None,
        "deadline": deadline.isoformat(),
        "source_name": "ANF International Careers (official)",
        "source_url": source_url,
        "location": location[:240] if location else None,
        "collected_at": datetime.now(timezone.utc).isoformat(),
    }


def collect_anf_jobs(found: dict[str, dict], today: date) -> int:
    """Collect active roles from ANF International's official careers page."""
    response = requests.get(
        ANF_CAREERS_URL,
        headers={**HEADERS, "Accept": "text/html,application/xhtml+xml"},
        timeout=40,
    )
    response.raise_for_status()
    final_url = getattr(response, "url", ANF_CAREERS_URL)
    final_host = (urlparse(final_url).hostname or "").lower().rstrip(".")
    if final_host not in {"anfintbd.com", "www.anfintbd.com"}:
        raise ValueError("ANF careers page redirected outside the official host")

    soup = BeautifulSoup(response.text, "html.parser")
    detail_urls = []
    for anchor in soup.find_all("a", href=True):
        source_url = urljoin(ANF_CAREERS_URL, anchor["href"]).split("#", 1)[0]
        if same_anf_job_url(source_url) and source_url not in detail_urls:
            detail_urls.append(source_url)

    browser_used = False
    if not detail_urls:
        try:
            rendered_html, rendered_url = render_official_page(
                ANF_CAREERS_URL, {"anfintbd.com", "www.anfintbd.com"}
            )
            rendered_host = (urlparse(rendered_url).hostname or "").lower().rstrip(".")
            if rendered_host not in {"anfintbd.com", "www.anfintbd.com"}:
                raise ValueError("Rendered ANF page redirected outside the official host")
            rendered_soup = BeautifulSoup(rendered_html, "html.parser")
            for anchor in rendered_soup.find_all("a", href=True):
                source_url = urljoin(rendered_url, anchor["href"]).split("#", 1)[0]
                if same_anf_job_url(source_url) and source_url not in detail_urls:
                    detail_urls.append(source_url)
            if detail_urls:
                soup = rendered_soup
                browser_used = True
        except Exception as exc:
            DEBUG_INFO["anf_browser_fallback"] = {
                "error": f"{type(exc).__name__}: {exc}"
            }

    matches = 0
    detail_errors = []
    for source_url in detail_urls:
        try:
            detail_response = requests.get(
                source_url,
                headers={**HEADERS, "Accept": "text/html,application/xhtml+xml"},
                timeout=30,
            )
            detail_response.raise_for_status()
            detail_url = getattr(detail_response, "url", source_url)
            if not same_anf_job_url(detail_url):
                raise ValueError("ANF job detail redirected outside the official careers path")
            detail_soup = BeautifulSoup(detail_response.text, "html.parser")
            vacancy = parse_anf_job_detail(detail_soup, source_url, today)
            if vacancy:
                found[vacancy["id"]] = vacancy
                matches += 1
        except Exception as exc:
            detail_errors.append(f"{source_url}: {type(exc).__name__}: {exc}")

    DEBUG_INFO["anf_careers"] = {
        "status": response.status_code,
        "listing_anchors": len(soup.find_all("a", href=True)),
        "detail_pages_found": len(detail_urls),
        "matched_active_jobs": matches,
        "detail_errors": detail_errors,
        "browser_rendered": browser_used,
    }
    print(
        f"DEBUG ANF careers anchors={len(soup.find_all('a', href=True))} "
        f"detail_pages={len(detail_urls)} matched={matches} "
        f"detail_errors={len(detail_errors)}"
    )
    return matches


ESDO_CAREERS_URL = "https://esdo.net.bd/career/"
ESDO_PDF_PREFIX = "/ESDO/erp/HR/PDF/VacancyAnnouncement/"


def same_esdo_pdf_url(url: str) -> bool:
    """Accept only ESDO vacancy PDFs linked from the official ESDO career page."""
    try:
        parsed = urlparse(url)
        path = parsed.path or ""
        return (
            parsed.scheme == "https"
            and (parsed.hostname or "").lower().rstrip(".") == "datum.bd"
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
            and path.startswith(ESDO_PDF_PREFIX)
            and path.lower().endswith(".pdf")
        )
    except ValueError:
        return False


def same_esdo_apply_url(url: str) -> bool:
    """Accept only the official ESDO eRecruitment sign-in/application portal."""
    try:
        parsed = urlparse(url)
        return (
            parsed.scheme == "https"
            and (parsed.hostname or "").lower().rstrip(".") == "datum.bd"
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
            and parsed.path.rstrip("/") == "/ESDO/career"
        )
    except ValueError:
        return False


def esdo_value_after(lines: list[str], label: str):
    wanted = label.casefold().rstrip(":")
    for index, value in enumerate(lines[:-1]):
        if value.casefold().rstrip(":") == wanted:
            for candidate in lines[index + 1:]:
                if candidate and candidate.casefold() not in {
                    "show more", "salary", "age limit", "published on",
                    "application deadline", "application method",
                }:
                    return candidate
    return None


def esdo_date_from_text(value: str):
    match = re.search(r"\b(\d{1,2}\s+[A-Za-z]{3,9}\s+20\d{2})\b", clean(value), re.I)
    return parse_english_date(match.group(1)) if match else None


def parse_esdo_careers(soup: BeautifulSoup, today: date) -> list[dict]:
    """Parse current vacancy cards from ESDO's own page and their linked circular PDFs."""
    vacancies = []
    seen = set()
    for anchor in soup.find_all("a", href=True):
        if clean(anchor.get_text(" ", strip=True)).casefold() != "circular pdf":
            continue
        source_url = urljoin(ESDO_CAREERS_URL, anchor["href"]).split("#", 1)[0]
        if not same_esdo_pdf_url(source_url) or source_url in seen:
            continue

        card = anchor
        card_lines = []
        title = None
        deadline = None
        for _ in range(9):
            if card.parent is None:
                break
            card = card.parent
            lines = [clean(str(value)) for value in card.stripped_strings if clean(str(value))]
            text = " ".join(lines)
            heading = next(
                (
                    clean(node.get_text(" ", strip=True))
                    for node in card.find_all(["h2", "h3", "h4", "h5"])
                    if 3 <= len(clean(node.get_text(" ", strip=True))) <= 240
                ),
                None,
            )
            deadline_match = re.search(
                r"Application\s+deadline\s*:?\s*(\d{1,2}\s+[A-Za-z]{3,9}\s+20\d{2})",
                text,
                re.I,
            )
            candidate_deadline = (
                parse_english_date(deadline_match.group(1))
                if deadline_match else None
            )
            if heading and candidate_deadline:
                title, deadline, card_lines = heading, candidate_deadline, lines
                break

        if not title or not deadline or deadline < today:
            continue

        location = esdo_value_after(card_lines, "Location")
        if location:
            # Repair the single visibly corrupted Bengali word in the official page text.
            location = location.replace("অíফস", "অফিস")
        published = esdo_date_from_text(esdo_value_after(card_lines, "Published on") or "")
        vacancy_raw = esdo_value_after(card_lines, "Vacancy")
        vacancy_match = re.search(r"\b(\d{1,4})\b", vacancy_raw or "")
        application_method = esdo_value_after(card_lines, "Application Method")
        application_url = next(
            (
                urljoin(ESDO_CAREERS_URL, item["href"]).split("#", 1)[0]
                for item in card.find_all("a", href=True)
                if clean(item.get_text(" ", strip=True)).casefold() == "apply now"
                and same_esdo_apply_url(urljoin(ESDO_CAREERS_URL, item["href"]))
            ),
            None,
        )
        vacancy_count = vacancy_match.group(1) if vacancy_match else None

        filename = urlparse(source_url).path.rstrip("/").split("/")[-1]
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", filename.rsplit(".", 1)[0]).strip("-")
        if not slug:
            continue
        seen.add(source_url)
        vacancies.append({
            "id": "esdo-" + slug[:110],
            "title": title[:240],
            "organization": "Eco-Social Development Organization (ESDO/NGO)",
            "category": "private",
            "division": infer_division(location or ""),
            "published_at": published.isoformat() if published and published <= today else None,
            "deadline": deadline.isoformat(),
            "source_name": "ESDO Careers (official)",
            "source_url": source_url,
            "application_url": application_url,
            "application_method": application_method,
            "location": location[:240] if location else None,
            "vacancy": vacancy_count,
            "collected_at": datetime.now(timezone.utc).isoformat(),
        })
    return vacancies


def collect_esdo_jobs(found: dict[str, dict], today: date) -> int:
    """Collect active ESDO NGO vacancies, following only PDF links listed on its own page."""
    response = requests.get(
        ESDO_CAREERS_URL,
        headers={**HEADERS, "Accept": "text/html,application/xhtml+xml"},
        timeout=40,
    )
    response.raise_for_status()
    final_url = getattr(response, "url", ESDO_CAREERS_URL)
    final_host = (urlparse(final_url).hostname or "").lower().rstrip(".")
    if final_host not in {"new.esdo.net.bd", "esdo.net.bd"}:
        raise ValueError("ESDO careers page redirected outside the official ESDO domain")

    soup = BeautifulSoup(response.text, "html.parser")
    vacancies = parse_esdo_careers(soup, today)
    for vacancy in vacancies:
        found[vacancy["id"]] = vacancy
    DEBUG_INFO["esdo_careers"] = {
        "status": response.status_code,
        "listing_anchors": len(soup.find_all("a", href=True)),
        "matched_active_jobs": len(vacancies),
    }
    print(
        f"DEBUG ESDO careers anchors={len(soup.find_all('a', href=True))} "
        f"matched={len(vacancies)}"
    )
    return len(vacancies)




def is_approved_job_detail_url(job: dict, url: str) -> bool:
    """Allow detail extraction only from the exact official career hosts and detail routes."""
    source_name = str(job.get("source_name") or "")
    if source_name.startswith("BRAC Careers"):
        return same_brac_source(url)
    if source_name.startswith("PulseTech Careers"):
        if not same_employer_job_url(url, "pulsetechltd.com", "/careers/") and not same_employer_job_url(
            url, "www.pulsetechltd.com", "/careers/"
        ):
            return False
        path_parts = [part for part in urlparse(url).path.split("/") if part]
        return len(path_parts) >= 3
    if source_name.startswith("RSC Careers"):
        return same_rsc_job_url(url)
    if source_name.startswith("Fakir Group Careers"):
        return same_fakir_job_url(url)
    if source_name.startswith("ANF International Careers"):
        return same_anf_job_url(url)
    if source_name == "Teletalk Alljobs":
        return safe_teletalk_notice_page_url(url)
    return False


def parse_official_job_detail_sections(page_html: str) -> dict[str, str]:
    """Extract factual job sections from an official HTML detail page."""
    soup = BeautifulSoup(page_html or "", "html.parser")
    for element in soup.find_all(
        ["script", "style", "nav", "header", "footer", "form", "noscript", "iframe", "svg"]
    ):
        element.decompose()

    root = soup.find("main") or soup.find("article") or soup.body or soup
    heading_tags = {"h2", "h3", "h4"}
    sections: dict[str, list[str]] = {}

    def field_for_heading(value: str) -> str | None:
        label = clean(value).casefold().rstrip(":")
        if re.search(r"\b(key )?responsibilities\b|\bduties\b|\baccountabilities\b", label):
            return "responsibilities"
        if re.search(r"\b(required )?qualifications?\b|\brequirements?\b|\b(required )?skills?\b", label):
            return "requirements"
        if re.search(r"\bwhat we offer\b|\bbenefits?\b|\bperks\b", label):
            return "benefits"
        if re.search(r"\bhow to apply\b|\bapplication process\b|\bapplication instructions\b", label):
            return "how_to_apply"
        if re.search(r"\b(job|role|position) description\b|\babout the role\b|\brole overview\b", label):
            return "description"
        if re.search(r"\bexperience\b", label):
            return "experience"
        return None

    ignored_lines = {
        "required", "preferred", "optional", "read more", "learn more",
        "apply now", "view details",
    }
    for heading in root.find_all(sorted(heading_tags)):
        field = field_for_heading(heading.get_text(" ", strip=True))
        if not field:
            continue

        pieces: list[str] = []
        for node in heading.next_elements:
            tag_name = getattr(node, "name", None)
            if tag_name in heading_tags:
                break
            if tag_name not in {"p", "li", "dd", "dt"}:
                continue
            if tag_name == "p" and node.find_parent("li") is not None:
                continue
            value = clean(node.get_text(" ", strip=True))
            if not value or value.casefold() in ignored_lines:
                continue
            if re.fullmatch(r"\d+\s+(responsibilities|benefits|qualifications|skills)", value, re.I):
                continue
            if len(value) >= 8 and value not in pieces:
                pieces.append(value)
        if pieces:
            sections.setdefault(field, []).extend(pieces)

    result = {}
    for field, values in sections.items():
        unique_values = list(dict.fromkeys(values))
        combined = "\n".join(unique_values).strip()
        if len(combined) >= 20:
            result[field] = combined[:9000]
    return result



def safe_teletalk_notice_page_url(value: str) -> bool:
    """Allow only a numeric notice detail page on the official Alljobs host."""
    try:
        parsed = urlparse(str(value or ""))
        return (
            parsed.scheme == "https"
            and (parsed.hostname or "").lower().rstrip(".") == "alljobs.teletalk.com.bd"
            and parsed.port in (None, 443)
            and not parsed.username
            and not parsed.password
            and re.fullmatch(r"/exam-notices/\d+/?", parsed.path or "") is not None
        )
    except ValueError:
        return False


def safe_teletalk_notice_pdf_url(value: str) -> bool:
    """Allow PDF circulars only on official Teletalk hosts and known notice paths."""
    try:
        parsed = urlparse(str(value or ""))
        host = (parsed.hostname or "").lower().rstrip(".")
        path = parsed.path or ""
        official_host = (
            host == "alljobs.teletalk.com.bd"
            or (
                host.endswith(".teletalk.com.bd")
                and host != "teletalk.com.bd"
            )
        )
        official_path = (
            path.startswith("/media/public/uploads/governments/jobs/")
            or path.startswith("/docs/")
        )
        return (
            parsed.scheme == "https"
            and official_host
            and parsed.port in (None, 443)
            and not parsed.username
            and not parsed.password
            and official_path
            and path.lower().endswith(".pdf")
        )
    except ValueError:
        return False


def teletalk_application_portal_pdf_from_html(page_html: str, page_url: str) -> str | None:
    """Use a single circular PDF from the job's own Teletalk application portal."""
    try:
        parsed_page = urlparse(page_url)
    except ValueError:
        return None
    host = (parsed_page.hostname or "").lower().rstrip(".")
    if (
        parsed_page.scheme != "https"
        or not host.endswith(".teletalk.com.bd")
        or host in {"teletalk.com.bd", "alljobs.teletalk.com.bd"}
    ):
        return None

    soup = BeautifulSoup(str(page_html or ""), "html.parser")
    candidates = set()
    for node in soup.find_all(["a", "iframe", "embed", "object"]):
        raw = node.get("href") or node.get("src") or node.get("data")
        if not isinstance(raw, str) or not raw.strip():
            continue
        candidate = urljoin(page_url, raw.strip())
        if not safe_teletalk_notice_pdf_url(candidate):
            continue
        parsed_candidate = urlparse(candidate)
        if (
            (parsed_candidate.hostname or "").lower().rstrip(".") == host
            and (parsed_candidate.path or "").startswith("/docs/")
        ):
            candidates.add(candidate)

    # Do not guess when the portal exposes more than one circular.
    return next(iter(candidates)) if len(candidates) == 1 else None


def teletalk_notice_pdf_from_html(page_html: str, page_url: str) -> str | None:
    """Find a PDF linked by the official Teletalk notice page, including JS-rendered markup."""
    source = str(page_html or "").replace(r"\/", "/").replace(r"\u002F", "/")
    soup = BeautifulSoup(source, "html.parser")
    candidates = []

    # The circular can be attached to a normal link, an embedded document, or a
    # data attribute used by a JavaScript click handler. Only exact allowlisted
    # Teletalk hosts and official circular folders are accepted.
    for node in soup.find_all(True):
        label = clean(node.get_text(" ", strip=True)).casefold() if node.name == "a" else ""
        priority = 0 if any(term in label for term in ("download notice", "view circular", "notice", "circular")) else 1
        for attribute in ("href", "src", "data", "data-href", "data-url", "data-pdf"):
            raw = node.get(attribute)
            if not raw or not isinstance(raw, str):
                continue
            href = urljoin(page_url, raw.strip())
            if safe_teletalk_notice_pdf_url(href):
                candidates.append((priority, href))

    # Some Alljobs builds put the circular URL inside an inline script or an
    # onclick handler instead of an href. Decode escaped slashes, then scan
    # candidate PDF strings and pass every result through the same strict URL
    # allowlist before accepting it.
    pdf_pattern = re.compile(
        r"""(?:(?:https?:)?//|/)[^"'<> \t\r\n]+?\.pdf(?:\?[^"'<> \t\r\n]*)?""",
        re.I,
    )
    for raw in pdf_pattern.findall(source):
        candidate = urljoin(page_url, raw.rstrip("),;"))
        if safe_teletalk_notice_pdf_url(candidate):
            candidates.append((0, candidate))

    if not candidates:
        return None
    return sorted(set(candidates), key=lambda item: (item[0], item[1]))[0][1]


def extract_teletalk_pdf_text(pdf_bytes: bytes) -> str:
    """Extract selectable text from an official Teletalk PDF; never OCR a scanned file."""
    from io import BytesIO
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(pdf_bytes), strict=False)
    page_text = []
    # Keep the extraction bounded so unusually large documents cannot create huge feeds.
    for page in reader.pages[:12]:
        try:
            value = page.extract_text() or ""
        except Exception:
            value = ""
        if value.strip():
            page_text.append(value)
    text_value = "\n".join(page_text)
    text_value = text_value.replace("\x00", " ").replace("\ufeff", " ")
    text_value = re.sub(r"[ \t]+\n", "\n", text_value)
    text_value = re.sub(r"\n[ \t]+", "\n", text_value)
    text_value = re.sub(r"\n{3,}", "\n\n", text_value)
    return text_value.strip()[:24000]


def align_extracted_notice_deadline_to_feed(
    notice_text: str | None,
    official_deadline: object,
) -> str | None:
    """Correct a misread deadline year only when day/month match Teletalk's feed.

    Some official PDFs contain selectable text whose embedded font mapping makes
    pypdf read the year incorrectly. Keep the original text unless the explicit
    'শেষ হবে' date has the same day and month as the independently collected
    official Teletalk deadline; in that narrow case, align only the year.
    """
    if notice_text is None:
        return None
    text_value = str(notice_text)
    try:
        target = datetime.strptime(str(official_deadline or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        return text_value

    pattern = re.compile(
        r"(শেষ\\s*হবে\\s*)([০-৯0-9]{1,2}\\s*[/.-]\\s*[০-৯0-9]{1,2}\\s*[/.-]\\s*[০-৯0-9]{4})"
    )

    def replace_date(match: re.Match) -> str:
        parts = re.split(r"\\s*[/.-]\\s*", match.group(2))
        try:
            day, month, year = (
                int(part.translate(BANGLA_DIGITS))
                for part in parts
            )
        except (TypeError, ValueError):
            return match.group(0)
        if day != target.day or month != target.month or year == target.year:
            return match.group(0)
        corrected = (
            f"{target.day:02d}/{target.month:02d}/{target.year:04d}"
            .translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))
        )
        return match.group(1) + corrected

    return pattern.sub(replace_date, text_value, count=1)


def extract_job_specific_notice_excerpt(pdf_text: str, job: dict) -> str | None:
    """Return text near this post's actual title, not a guessed or unrelated summary."""
    source_text = re.sub(r"\s+", " ", str(pdf_text or "")).strip()
    if len(source_text) < 350:
        return None

    titles = [
        str(job.get("title") or "").strip(),
        str(job.get("title_en") or "").strip(),
    ]
    match_at = None
    for title in titles:
        if len(title) < 4:
            continue
        at = source_text.casefold().find(title.casefold())
        if at >= 0:
            match_at = at
            break
    if match_at is None:
        return None

    # The PDF may contain a multi-post table. Keep a bounded surrounding excerpt,
    # which usually includes the row's grade/vacancy/qualification and nearby terms.
    start = max(0, match_at - 1800)
    end = min(len(source_text), match_at + 5200)
    excerpt = source_text[start:end].strip()
    useful_terms = re.compile(
        r"যোগ্যতা|শিক্ষাগত|অভিজ্ঞতা|বেতন|গ্রেড|বয়স|বয়স|আবেদনের শর্ত|"
        r"qualification|education|experience|salary|pay scale|grade|age limit",
        re.I,
    )
    if len(excerpt) < 450 or not useful_terms.search(excerpt):
        return None
    return excerpt[:7000]


def fetch_teletalk_notice_group(group_jobs: list[dict]) -> tuple[str, str | None, str | None, str | None]:
    """Fetch one official PDF per employer/deadline group from Alljobs notice pages."""
    representative = group_jobs[0]
    job_code = str(representative.get("job_code") or "").strip()
    if not job_code.isdigit():
        return "", None, None, "invalid Teletalk job code"

    page_url = str(
        representative.get("official_notice_page")
        or f"https://alljobs.teletalk.com.bd/exam-notices/{job_code}"
    )
    if not safe_teletalk_notice_page_url(page_url):
        return "", None, None, "notice page is outside the official Alljobs route"

    final_page_url = page_url
    verified_pdf_url = None
    try:
        page_response = requests.get(
            page_url,
            headers={**HEADERS, "Accept": "text/html,application/xhtml+xml"},
            timeout=18,
        )
        page_response.raise_for_status()
        final_page_url = getattr(page_response, "url", None) or page_url
        if not safe_teletalk_notice_page_url(final_page_url):
            raise ValueError("Teletalk notice page redirected outside the official route")

        # Prefer the application portal's own circular when it exposes exactly
        # one current PDF. Alljobs mirror copies can occasionally disagree with
        # the live application portal on dates or other circular details.
        application_portal_pdf = None
        application_source_url = str(representative.get("source_url") or "").strip()
        try:
            source_parsed = urlparse(application_source_url)
            source_host = (source_parsed.hostname or "").lower().rstrip(".")
            if (
                source_parsed.scheme == "https"
                and source_host.endswith(".teletalk.com.bd")
                and source_host not in {"teletalk.com.bd", "alljobs.teletalk.com.bd"}
            ):
                circulars_url = f"https://{source_host}/circulars.php"
                circulars_response = requests.get(
                    circulars_url,
                    headers={**HEADERS, "Accept": "text/html,application/xhtml+xml"},
                    timeout=12,
                )
                circulars_response.raise_for_status()
                application_portal_pdf = teletalk_application_portal_pdf_from_html(
                    circulars_response.text,
                    circulars_url,
                )
        except Exception:
            # Keep the established Alljobs fallback for portals that do not
            # expose a simple, unique circular link.
            application_portal_pdf = None

        alljobs_pdf = teletalk_notice_pdf_from_html(
            page_response.text,
            final_page_url,
        )
        pdf_candidates = []
        for candidate in (application_portal_pdf, alljobs_pdf):
            if candidate and candidate not in pdf_candidates:
                pdf_candidates.append(candidate)

        rendered_html = ""
        browser_error = None
        browser_render_attempted = False
        if not pdf_candidates:
            # Alljobs may hydrate its circular link only after browser rendering.
            try:
                browser_render_attempted = True
                rendered_html, rendered_page_url = render_official_page(
                    final_page_url,
                    {"alljobs.teletalk.com.bd"},
                    click_text="View Circular",
                )
                if safe_teletalk_notice_pdf_url(rendered_page_url):
                    pdf_candidates.append(rendered_page_url)
                elif safe_teletalk_notice_page_url(rendered_page_url):
                    final_page_url = rendered_page_url
                    rendered_pdf = teletalk_notice_pdf_from_html(
                        rendered_html,
                        final_page_url,
                    )
                    if rendered_pdf:
                        pdf_candidates.append(rendered_pdf)
            except Exception as browser_exc:
                browser_error = f"{type(browser_exc).__name__}: {browser_exc}"

        pdf_errors = []

        def download_verified_pdf(candidate_url: str) -> tuple[str, str]:
            response = requests.get(
                candidate_url,
                headers={**HEADERS, "Accept": "application/pdf,*/*"},
                timeout=25,
            )
            response.raise_for_status()
            final_url = getattr(response, "url", None) or candidate_url
            if not safe_teletalk_notice_pdf_url(final_url):
                raise ValueError("circular PDF redirected outside the approved official folder")
            if (
                "pdf" not in str(response.headers.get("content-type", "")).casefold()
                and not response.content.startswith(b"%PDF")
            ):
                raise ValueError("official circular response was not a PDF")
            return final_url, extract_teletalk_pdf_text(response.content)

        # Try the application portal's own PDF first, then the same notice's
        # official Alljobs mirror. A valid scanned PDF is still retained.
        for candidate in pdf_candidates:
            try:
                final_pdf_url, pdf_text = download_verified_pdf(candidate)
                if len(pdf_text) < 350:
                    return (
                        final_page_url,
                        final_pdf_url,
                        None,
                        "official circular has no selectable text; scanned PDFs are not OCR-processed",
                    )
                return final_page_url, final_pdf_url, pdf_text, None
            except Exception as pdf_exc:
                pdf_errors.append(
                    f"{candidate}: {type(pdf_exc).__name__}: {pdf_exc}"
                )

        # If a previously discovered portal/mirror URL was broken, render the
        # Alljobs notice page once before giving up; its live "View Circular"
        # control may reveal a working official PDF that static HTML omits.
        if not browser_render_attempted:
            try:
                browser_render_attempted = True
                rendered_html, rendered_page_url = render_official_page(
                    final_page_url,
                    {"alljobs.teletalk.com.bd"},
                    click_text="View Circular",
                )
                rendered_candidate = None
                if safe_teletalk_notice_pdf_url(rendered_page_url):
                    rendered_candidate = rendered_page_url
                elif safe_teletalk_notice_page_url(rendered_page_url):
                    final_page_url = rendered_page_url
                    rendered_candidate = teletalk_notice_pdf_from_html(
                        rendered_html,
                        final_page_url,
                    )
                if rendered_candidate and rendered_candidate not in pdf_candidates:
                    final_pdf_url, pdf_text = download_verified_pdf(rendered_candidate)
                    if len(pdf_text) < 350:
                        return (
                            final_page_url,
                            final_pdf_url,
                            None,
                            "official circular has no selectable text; scanned PDFs are not OCR-processed",
                        )
                    return final_page_url, final_pdf_url, pdf_text, None
            except Exception as browser_exc:
                pdf_errors.append(
                    f"browser-rendered official PDF: {type(browser_exc).__name__}: {browser_exc}"
                )

        if not pdf_candidates and browser_error:
            pdf_errors.append(f"browser render failed: {browser_error}")
        raise ValueError(
            "all official circular PDF candidates failed: "
            + (" | ".join(pdf_errors[:3]) if pdf_errors else "no official PDF link was found")[:1200]
        )
    except Exception as exc:
        return (
            final_page_url or page_url,
            verified_pdf_url,
            None,
            f"{type(exc).__name__}: {exc}",
        )


def enrich_teletalk_job_details(jobs: list[dict]) -> dict[str, int]:
    """Extract post-specific text from official Teletalk circular PDFs."""
    groups: dict[tuple[str, str, str], list[dict]] = {}
    for job in jobs:
        if not isinstance(job, dict) or job.get("source_name") != "Teletalk Alljobs":
            continue
        job_code = str(job.get("job_code") or "").strip()
        if not job_code.isdigit():
            continue
        job["official_notice_page"] = (
            f"https://alljobs.teletalk.com.bd/exam-notices/{job_code}"
        )
        key = (
            str(job.get("organization") or "").casefold(),
            str(job.get("source_url") or "").casefold(),
            str(job.get("deadline") or ""),
        )
        groups.setdefault(key, []).append(job)

    if not groups:
        return {"groups_attempted": 0, "pdfs_found": 0, "jobs_enriched": 0, "failed": 0}

    group_items = list(groups.values())
    attempted = len(group_items)
    pdfs_found = 0
    jobs_enriched = 0
    failed = 0
    failure_samples = []

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(fetch_teletalk_notice_group, group_items))

    for group_jobs, (page_url, pdf_url, pdf_text, error) in zip(group_items, results):
        checked_at = datetime.now(timezone.utc).isoformat()
        for job in group_jobs:
            job["official_notice_page"] = page_url or job.get("official_notice_page")
            if pdf_url:
                # Preserve a validated official PDF even when its scanned text
                # cannot be extracted or its post title does not match exactly.
                job["official_notice_pdf_url"] = pdf_url
                job["official_notice_pdf_checked_at"] = checked_at

        if pdf_url:
            pdfs_found += 1
        if error or not pdf_url or not pdf_text:
            failed += 1
            if error and len(failure_samples) < 8:
                failure_samples.append({
                    "organization": str(group_jobs[0].get("organization") or "")[:100],
                    "job_code": str(group_jobs[0].get("job_code") or ""),
                    "error": error[:300],
                })
            continue

        for job in group_jobs:
            excerpt = extract_job_specific_notice_excerpt(pdf_text, job)
            excerpt = align_extracted_notice_deadline_to_feed(
                excerpt,
                job.get("deadline"),
            )
            if not excerpt:
                continue
            job["official_notice_text"] = excerpt
            job["official_notice_verified"] = True
            job["official_notice_checked_at"] = checked_at
            jobs_enriched += 1

    summary = {
        "groups_attempted": attempted,
        "pdfs_found": pdfs_found,
        "jobs_enriched": jobs_enriched,
        "failed": failed,
        "failure_samples": failure_samples,
    }
    DEBUG_INFO["teletalk_notice_enrichment"] = summary
    print(
        "Teletalk notice enrichment: "
        f"groups={attempted} PDFs={pdfs_found} jobs_enriched={jobs_enriched} failed={failed}"
    )
    return summary


def enrich_official_job_details(jobs: list[dict] | object) -> dict[str, int]:
    """Fetch eligible employer detail pages and store their verified factual sections.

    Teletalk application landing pages are deliberately excluded: they are not
    individual job detail URLs and must not be mistaken for full vacancy content.
    """
    teletalk_summary = enrich_teletalk_job_details(
        [job for job in jobs if isinstance(job, dict)]
    )
    candidates = [
        job for job in jobs
        if isinstance(job, dict)
        and job.get("source_name") != "Teletalk Alljobs"
        and is_approved_job_detail_url(job, str(job.get("source_url") or ""))
    ]
    if not candidates:
        summary = {
            "attempted": 0,
            "enriched": 0,
            "failed": 0,
            "teletalk": teletalk_summary,
        }
        DEBUG_INFO["official_job_detail_enrichment"] = summary
        return summary

    def fetch_one(job: dict):
        source_url = str(job.get("source_url") or "")
        try:
            response = requests.get(
                source_url,
                headers={**HEADERS, "Accept": "text/html,application/xhtml+xml"},
                timeout=25,
            )
            response.raise_for_status()
            final_url = getattr(response, "url", None) or source_url
            if not is_approved_job_detail_url(job, final_url):
                raise ValueError("Official job detail redirected outside its approved detail route")

            fields = parse_official_job_detail_sections(response.text)
            # BRAC uses a client-rendered careers application. Use the existing
            # browser renderer only when its server response contains no job sections.
            if not fields and str(job.get("source_name", "")).startswith("BRAC Careers"):
                rendered_html, rendered_url = render_official_page(
                    source_url, {BRAC_HOST}
                )
                if not is_approved_job_detail_url(job, rendered_url):
                    raise ValueError("Rendered BRAC detail redirected outside the approved job route")
                fields = parse_official_job_detail_sections(rendered_html)
                final_url = rendered_url

            return job.get("id"), final_url, fields, None
        except Exception as exc:
            return job.get("id"), source_url, {}, f"{type(exc).__name__}: {exc}"

    enriched = 0
    failed = 0
    field_totals: dict[str, int] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for job_id, detail_url, fields, error in pool.map(fetch_one, candidates):
            if error:
                failed += 1
                continue
            if not fields:
                continue

            job = next((item for item in candidates if item.get("id") == job_id), None)
            if not job:
                continue
            for field, value in fields.items():
                previous_value = str(job.get(field) or "").strip()
                if len(value) > len(previous_value):
                    job[field] = value
                field_totals[field] = field_totals.get(field, 0) + 1
            job["detail_source_url"] = detail_url
            job["details_checked_at"] = datetime.now(timezone.utc).isoformat()
            job["details_verified"] = True
            enriched += 1

    summary = {
        "attempted": len(candidates),
        "enriched": enriched,
        "failed": failed,
        "fields_found": field_totals,
        "teletalk": teletalk_summary,
    }
    DEBUG_INFO["official_job_detail_enrichment"] = summary
    print(
        "Official job detail enrichment: "
        f"attempted={len(candidates)} enriched={enriched} failed={failed} "
        f"fields={json.dumps(field_totals, ensure_ascii=False)}"
    )
    return summary


def main() -> None:
    # Job deadlines are published in Bangladesh local dates, not GitHub runner UTC dates.
    today = bangladesh_today()
    now = datetime.now(timezone.utc)
    try:
        previous = json.loads(OUTPUT.read_text(encoding="utf-8")).get("jobs", [])
    except (OSError, json.JSONDecodeError):
        previous = []
    previous_by_id = {item.get("id"): item for item in previous if item.get("id")}
    found: dict[str, dict] = {}

    errors = []
    for label, collector in (
        ("published jobs API", collect_api_jobs),
        ("live jobs", collect_live_jobs),
        ("recruitment notices", collect_recruitment_notices),
        ("BCC e-recruitment notices", collect_bcc_notices),
        ("BRAC private careers", collect_brac_jobs),
        ("PulseTech private careers", collect_pulsetech_jobs),
        ("RSC private careers", collect_rsc_jobs),
        ("Fakir Group private careers", collect_fakirgroup_jobs),
        ("ANF International private careers", collect_anf_jobs),
        ("ESDO NGO careers", collect_esdo_jobs),
    ):
        try:
            collector(found, today)
        except Exception as exc:
            errors.append(f"{label}: {type(exc).__name__}: {exc}")
            print(f"WARNING {errors[-1]}")

    try:
        bpsc_updates = collect_bpsc_updates(today)
        print(f"Collected {len(bpsc_updates)} BPSC exam/result updates.")
    except Exception as exc:
        errors.append(f"BPSC exam/result updates: {type(exc).__name__}: {exc}")
        print(f"WARNING {errors[-1]}")
        try:
            previous_updates = json.loads(UPDATES_OUTPUT.read_text(encoding="utf-8")).get("updates", [])
        except (OSError, json.JSONDecodeError):
            previous_updates = []
        bpsc_updates = previous_updates

    # Preserve active private vacancies when a source temporarily returns an empty page
    # or fails (for example, a JS-rendered careers page or a TLS outage).
    preserved_private = preserve_unseen_active_private_jobs(found, previous, today)
    if preserved_private:
        print(f"Preserved {preserved_private} previously collected active private jobs.")

    # A Teletalk outage must not erase still-open government vacancies while
    # unrelated private career pages continue to return results.
    teletalk_source_errors = [
        error for error in errors
        if error.startswith(("published jobs API:", "live jobs:", "recruitment notices:"))
    ]
    if teletalk_has_query_errors(DEBUG_INFO):
        teletalk_source_errors.append("Teletalk API reported one or more partial search failures.")
    if teletalk_source_errors:
        preserved_teletalk = preserve_unseen_active_teletalk_jobs(found, previous, today)
        if preserved_teletalk:
            print(
                f"Preserved {preserved_teletalk} previously collected active "
                "Teletalk government jobs because the source was unavailable."
            )

    # Never erase a working feed just because every upstream job source failed
    # or temporarily returned an empty response.
    job_source_errors = [error for error in errors if not error.startswith("BPSC exam/result updates:")]
    if not found and previous and job_source_errors:
        print("WARNING All job sources failed; preserving the previous jobs feed.")
        found = current_previous_jobs(previous, today)

    # Add only details verified from an individual official employer job page.
    detail_summary = enrich_official_job_details(list(found.values()))
    if detail_summary.get("attempted", 0) == 0:
        DEBUG_INFO["official_job_detail_enrichment"] = detail_summary

    jobs = []
    for item in found.values():
        location_context = " ".join(
            clean(str(item.get(key) or ""))
            for key in ("location", "workplace", "district")
            if clean(str(item.get(key) or ""))
        )
        district_context = location_context or " ".join(
            clean(str(item.get(key) or ""))
            for key in ("title", "organization")
            if clean(str(item.get(key) or ""))
        )
        districts = item.get("districts")
        if not isinstance(districts, list) or not districts:
            districts = infer_districts(district_context)
        item["districts"] = districts
        item["district"] = districts[0] if len(districts) == 1 else None
        if not item.get("division"):
            item["division"] = infer_division_from_districts(districts)
        if not item.get("location") and len(districts) == 1:
            item["location"] = DISTRICT_LABELS.get(districts[0], districts[0].title())
        old = previous_by_id.get(item["id"], {})
        first_seen = old.get("first_seen") or now.isoformat()
        item["first_seen"] = first_seen
        # A missing new_until is calculated from first_seen, not the current run,
        # so an old job cannot become "new" again on every scheduled collection.
        try:
            first_seen_dt = datetime.fromisoformat(str(first_seen).replace("Z", "+00:00"))
            if first_seen_dt.tzinfo is None:
                first_seen_dt = first_seen_dt.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            first_seen_dt = now
        item["new_until"] = old.get("new_until") or (first_seen_dt + timedelta(days=7)).isoformat()
        jobs.append(item)

    jobs.sort(key=lambda item: item.get("published_at") or item.get("first_seen") or "", reverse=True)
    # Keep the published array and its count derived from the exact same list.
    # This prevents the headline count from disagreeing with the number of
    # records actually delivered to the website.
    published_jobs = jobs[:300]
    payload = {
        "updated_at": now.isoformat(),
        "source": BASE + "/api/v1/published-jobs/search",
        "source_name": "Teletalk Alljobs",
        "count": len(published_jobs),
        "jobs": published_jobs,
        "errors": errors,
        "diagnostics": DEBUG_INFO,
        "note": (
            "Automatically collected from official Teletalk Alljobs, BCC e-Recruitment, BRAC Careers, PulseTech Careers, RSC Careers, Fakir Group Careers, ANF International Careers and ESDO Careers where available. Always open the original source "
            "and verify application status and deadline before applying. Unknown deadlines are not guessed."
        ),
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    updates_payload = {
        "updated_at": now.isoformat(),
        "source_name": "বাংলাদেশ সরকারি কর্ম কমিশন (BPSC)",
        "count": len(bpsc_updates),
        "updates": bpsc_updates,
        "note": "শুধু BPSC-এর অফিসিয়াল নোটিশ পৃষ্ঠা থেকে পরীক্ষার সময়সূচি, প্রবেশপত্র ও ফলাফল সংক্রান্ত তথ্য সংগ্রহ করা হয়। আবেদন বা পরীক্ষার চূড়ান্ত তথ্য মূল নোটিশে যাচাই করুন।",
    }
    UPDATES_OUTPUT.write_text(json.dumps(updates_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Collected {payload['count']} job notices (published array: {len(payload['jobs'])}) and {len(bpsc_updates)} BPSC updates.")


if __name__ == "__main__":
    main()
