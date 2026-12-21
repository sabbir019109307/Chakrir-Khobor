# Free monitoring mode: website checks and Bengali rule-based analysis require no paid AI API.
#!/usr/bin/env python3
"""Daily public-site smoke monitor for Chakrir Khobor."""
# Fast-path generated static job pages; reserve browser runs for interactive pages.
import asyncio, html, json, os, re, sys
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urljoin, urlparse
from playwright.async_api import async_playwright

BASE = os.getenv("SITE_URL", "https://chakrir-khobor.pages.dev").rstrip("/")
# Covers every sitemap route plus a buffer for newly published pages.
MAX_PAGES = int(os.getenv("MAX_PAGES", "220"))
report = {"site": BASE, "checked_at": datetime.now(timezone.utc).isoformat(), "status": "ok", "pages": [], "issues": []}

def add_issue(kind, url, detail):
    report["issues"].append({"type": kind, "url": url, "detail": str(detail)[:500]})


async def inspect_static_job_page(context, url):
    """Check generated job-detail HTML without launching a full browser page."""
    response = await context.request.get(url, timeout=15000)
    status = response.status
    source = await response.text()
    title_match = re.search(r"<title\b[^>]*>(.*?)</title>", source, re.I | re.S)
    title = html.unescape(re.sub(r"<[^>]+>", "", title_match.group(1))).strip() if title_match else ""
    body_match = re.search(r"<body\b[^>]*>(.*?)</body>", source, re.I | re.S)
    body_source = body_match.group(1) if body_match else source
    body_source = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", body_source, flags=re.I | re.S)
    body_text = html.unescape(re.sub(r"<[^>]+>", " ", body_source))
    body_text = re.sub(r"\s+", " ", body_text).strip()
    if status >= 400:
        add_issue("page_http_error", url, status)
    if not title:
        add_issue("missing_title", url, "পেজের title পাওয়া যায়নি")
    if not body_text:
        add_issue("empty_page", url, "পেজের মূল কনটেন্ট খালি")
    report["pages"].append({
        "url": url, "http_status": status, "title": title,
        "runtime_errors": 0, "failed_resources": 0, "static_check": True
    })


ISSUE_GUIDANCE = {
    'page_http_error': ('পেজ খোলা যাচ্ছে না', 'ব্যবহারকারী এই পেজে ঢুকতে বা তথ্য দেখতে বাধা পেতে পারেন।', 'পেজের ঠিকানা, সার্ভার এবং Cloudflare Pages ডিপ্লয়মেন্ট পরীক্ষা করুন।'),
    'missing_title': ('পেজের শিরোনাম অনুপস্থিত', 'ব্রাউজার ট্যাব ও সার্চ ইঞ্জিনে পেজটি সঠিকভাবে চেনা কঠিন হতে পারে।', 'পেজের HTML-এ উপযুক্ত title যোগ করুন।'),
    'empty_page': ('পেজে কোনো মূল কনটেন্ট নেই', 'ব্যবহারকারী খালি পেজ দেখতে পারেন।', 'পেজের HTML, ডেটা লোড এবং JavaScript ত্রুটি পরীক্ষা করুন।'),
    'javascript_runtime_error': ('পেজের JavaScript-এ ত্রুটি', 'কিছু বাটন, ফর্ম বা পেজের অংশ কাজ নাও করতে পারে।', 'ব্রাউজার কনসোলের ত্রুটির লাইন দেখে সংশ্লিষ্ট JavaScript ঠিক করুন।'),
    'same_origin_resource_error': ('ওয়েবসাইটের একটি ফাইল লোড হয়নি', 'ছবি, CSS, JavaScript বা API ফাইল না এলে পেজের কিছু অংশ ঠিকমতো নাও চলতে পারে।', 'রিপোর্টে দেওয়া ফাইলের URL ও HTTP status পরীক্ষা করুন।'),
    'navigation_failed': ('পেজে সংযোগ করা যায়নি', 'ব্যবহারকারী পেজটি খুলতে নাও পারেন।', 'নেটওয়ার্ক, DNS, SSL এবং পেজের ঠিকানা পরীক্ষা করুন।'),
    'sitemap_unavailable': ('সাইটম্যাপ পাওয়া যায়নি', 'সার্চ ইঞ্জিনে নতুন পেজ খুঁজে পেতে দেরি হতে পারে।', 'sitemap.xml এবং Cloudflare Pages-এর প্রকাশনা পরীক্ষা করুন।'),
    'mobile_homepage_load_failed': ('মোবাইলে হোমপেজ খোলে না', 'মোবাইল ব্যবহারকারীরা ওয়েবসাইটে প্রবেশ করতে নাও পারেন।', 'মোবাইল ব্রাউজারে হোমপেজ, নেটওয়ার্ক এবং প্রকাশিত ফাইল পরীক্ষা করুন।'),
    'mobile_menu_missing': ('মোবাইল মেনু বাটন পাওয়া যায়নি', 'মোবাইল ব্যবহারকারীরা নেভিগেশন খুলতে পারবেন না।', 'হোমপেজের #menuBtn এবং মোবাইল CSS পরীক্ষা করুন।'),
    'quick_menu_missing': ('দ্রুত মেনু বাটন পাওয়া যায়নি', 'দ্রুত নেভিগেশনের সুবিধা ব্যবহার করা যাবে না।', 'হোমপেজের #quickMenuToggle ও #quickPanel পরীক্ষা করুন।'),
    'button_function_failed': ('একটি বাটন প্রত্যাশামতো কাজ করেনি', 'সংশ্লিষ্ট মেনু বা নিয়ন্ত্রণ ব্যবহার করা কঠিন হতে পারে।', 'বাটনের click handler, aria-expanded এবং সংশ্লিষ্ট panel পরীক্ষা করুন।'),
    'division_filter_missing': ('বিভাগের বাটন পাওয়া যায়নি', 'ব্যবহারকারীরা বিভাগ অনুযায়ী চাকরি খুঁজতে পারবেন না।', 'বিভাগ তালিকার HTML এবং data-division মান পরীক্ষা করুন।'),
    'division_filter_failed': ('বিভাগভিত্তিক ফিল্টার কাজ করছে না', 'ব্যবহারকারী ভুল বা অন্য বিভাগের চাকরি দেখতে পারেন।', 'বিভাগ নির্বাচন, চাকরির ডেটা এবং ফিল্টার ফাংশন পরীক্ষা করুন।'),
    'mobile_functional_test_failed': ('মোবাইল কার্যকরী পরীক্ষা সম্পন্ন হয়নি', 'মোবাইলের কিছু সুবিধা যাচাই করা যায়নি।', 'রিপোর্টের টেকনিক্যাল বিবরণ দেখে পরীক্ষার পরিবেশ বা পেজের ত্রুটি পরীক্ষা করুন।'),
    'mobile_horizontal_overflow': ('মোবাইল স্ক্রিনে আড়াআড়ি স্ক্রল তৈরি হয়েছে', 'কিছু লেখা বা বাটন স্ক্রিনের বাইরে চলে যেতে পারে।', 'মোবাইল CSS, grid/flex width এবং দীর্ঘ লিংকের wrapping ঠিক করুন।'),
    'admin_dashboard_unavailable': ('অ্যাডমিন রিপোর্ট পেজ খোলা যায়নি', 'আপনি দৈনিক পরীক্ষা বা ব্যবহারকারীর রিপোর্ট দেখতে পারবেন না।', 'site-admin.html-এর প্রকাশনা, লগইন ফর্ম এবং Supabase module লোড পরীক্ষা করুন।'),
    'admin_dashboard_login_missing': ('অ্যাডমিন লগইন ফর্ম পাওয়া যায়নি', 'সাইট-মালিক হিসেবে ড্যাশবোর্ডে প্রবেশ করা যাবে না।', 'site-admin.html-এর loginPanel, email/password input এবং loginForm পরীক্ষা করুন।'),
    'admin_dashboard_mobile_overflow': ('মোবাইল স্ক্রিনে অ্যাডমিন ড্যাশবোর্ড বাইরে বেরিয়েছে', 'রিপোর্ট, নোটিফিকেশন বাটন বা লেখা স্ক্রিনের বাইরে চলে যেতে পারে।', 'site-admin.html-এর row/flex/grid width, min-width এবং text wrapping পরীক্ষা করুন।'),
    'link_discovery_failed': ('পেজের ভেতরের লিংক তালিকা পড়া যায়নি', 'মূল পেজ খুললেও কিছু অভ্যন্তরীণ পেজ স্বয়ংক্রিয়ভাবে তালিকায় নাও আসতে পারে।', 'পেজ স্থির হওয়ার পর লিংক তালিকা আবার পড়ুন; প্রয়োজন হলে পেজের পুনরায় নেভিগেশন পরীক্ষা করুন।'),
    'pwa_manifest_invalid': ('অ্যাপের Manifest ফাইল সঠিক নয়', 'অ্যাপ ইনস্টল বা আইকন দেখাতে সমস্যা হতে পারে।', 'manifest.json-এর JSON, name, start_url, display এবং icons যাচাই করুন।'),
    'pwa_icon_missing': ('অ্যাপের একটি আইকন পাওয়া যায়নি', 'অ্যাপ ইনস্টল বা হোম স্ক্রিনে সঠিক আইকন দেখা নাও যেতে পারে।', 'manifest.json-এ দেওয়া আইকনের ঠিকানা, ফাইল এবং image content-type পরীক্ষা করুন।'),
    'service_worker_unavailable': ('অ্যাপের Service Worker পাওয়া যায়নি', 'অফলাইন ক্যাশ ও পুশ নোটিফিকেশন কাজ নাও করতে পারে।', 'sw.js প্রকাশিত আছে কি না এবং JavaScript syntax পরীক্ষা করুন।'),
    'monitor_execution_failed': ('স্বয়ংক্রিয় পরীক্ষা চালানো যায়নি', 'আজকের ওয়েবসাইটের অবস্থা নিশ্চিত করা যায়নি।', 'GitHub Actions-এর লগে Python/Playwright ইনস্টল বা চালানোর ধাপ পরীক্ষা করুন।'),
    'monitor_step_failed': ('পরীক্ষার ধাপ ব্যর্থ হয়েছে', 'আজকের পরীক্ষার ফল সম্পূর্ণ নাও হতে পারে।', 'GitHub Actions রান লগ খুলে ব্যর্থ ধাপটি পরীক্ষা করুন。'.replace('。','।')),

    'job_feed_unavailable': ('চাকরির তালিকার ডেটা পাওয়া যায়নি', 'ব্যবহারকারীরা নতুন চাকরির বিজ্ঞপ্তি দেখতে নাও পারেন।', 'jobs.json ফাইল, Cloudflare Pages প্রকাশনা এবং চাকরি সংগ্রহের GitHub Actions পরীক্ষা করুন।'),
    'job_feed_empty': ('চাকরির তালিকা খালি', 'ওয়েবসাইটে কোনো চাকরির বিজ্ঞপ্তি দেখানো নাও হতে পারে।', 'Teletalk ও অন্যান্য অফিসিয়াল উৎসের সংগ্রহ রান এবং jobs.json পরীক্ষা করুন।'),
    'job_feed_stale': ('চাকরির তালিকার ডেটা পুরোনো', 'সাম্প্রতিক চাকরির বিজ্ঞপ্তি ওয়েবসাইটে যুক্ত হতে দেরি হতে পারে।', 'Collect Bangladesh job notices workflow-এর সর্বশেষ রান ও উৎসের অবস্থা পরীক্ষা করুন।'),
    'job_feed_source_error': ('চাকরির তথ্যের একটি উৎসে সমস্যা', 'সেই উৎসের নতুন বিজ্ঞপ্তি সাময়িকভাবে সংগ্রহ নাও হতে পারে; সংরক্ষিত সক্রিয় বিজ্ঞপ্তি রাখা হয়েছে কি না যাচাই করুন।', 'রিপোর্টের উৎস-ত্রুটি দেখুন এবং সংশ্লিষ্ট অফিসিয়াল সাইট/Teletalk API আবার সচল হয়েছে কি না পরীক্ষা করুন।'),
    'job_feed_count_mismatch': ('চাকরির তালিকার মোট সংখ্যায় অমিল', 'কিছু চাকরি গণনায় বা প্রদর্শনে বাদ পড়তে পারে।', 'jobs.json-এর count এবং jobs তালিকার প্রকৃত সংখ্যার মিল পরীক্ষা করুন।'),
    'job_feed_duplicate_ids': ('একই চাকরির বিজ্ঞপ্তি একাধিকবার এসেছে', 'ব্যবহারকারীরা একই বিজ্ঞপ্তি বারবার দেখতে পারেন।', 'চাকরি সংগ্রাহকের deduplication এবং job ID তৈরির নিয়ম পরীক্ষা করুন।'),
    'job_feed_expired_jobs': ('মেয়াদ শেষ হওয়া চাকরির বিজ্ঞপ্তি তালিকায় আছে', 'ব্যবহারকারী বন্ধ হয়ে যাওয়া চাকরিতে আবেদন করতে পারেন।', 'চাকরির deadline এবং Bangladesh সময় অনুযায়ী expired filter পরীক্ষা করুন।'),
}

def inspect_job_feed(payload, now=None):
    """Return deterministic findings for the published jobs feed."""
    findings = []
    feed_url = BASE + "/jobs.json"
    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
        return [{"type": "job_feed_unavailable", "url": feed_url, "detail": "jobs.json-এ বৈধ jobs তালিকা পাওয়া যায়নি"}]

    jobs = payload["jobs"]
    declared_count = payload.get("count")
    if type(declared_count) is not int or declared_count != len(jobs):
        findings.append({"type": "job_feed_count_mismatch", "url": feed_url, "detail": f"count={declared_count!r}; jobs তালিকার সংখ্যা={len(jobs)}"})
    if not jobs:
        findings.append({"type": "job_feed_empty", "url": feed_url, "detail": "jobs তালিকায় কোনো বিজ্ঞপ্তি নেই"})

    ids = [str(item.get("id")).strip() for item in jobs if isinstance(item, dict) and item.get("id")]
    duplicates = sorted({job_id for job_id in ids if ids.count(job_id) > 1})
    if duplicates:
        findings.append({"type": "job_feed_duplicate_ids", "url": feed_url, "detail": "ডুপ্লিকেট job ID: " + ", ".join(duplicates[:10])})

    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)
    bangladesh_today = current_time.astimezone(ZoneInfo("Asia/Dhaka")).date()
    expired = []
    for item in jobs:
        if not isinstance(item, dict):
            continue
        raw_deadline = str(item.get("deadline") or "").strip()
        if not raw_deadline:
            continue
        try:
            deadline = datetime.strptime(raw_deadline[:10], "%Y-%m-%d").date()
        except ValueError:
            continue
        if deadline < bangladesh_today:
            expired.append(str(item.get("title") or item.get("id") or "অজানা বিজ্ঞপ্তি"))
    if expired:
        findings.append({"type": "job_feed_expired_jobs", "url": feed_url, "detail": f"{len(expired)}টি মেয়াদোত্তীর্ণ বিজ্ঞপ্তি: " + "; ".join(expired[:5])})

    source_errors = []
    raw_errors = payload.get("errors") or []
    if isinstance(raw_errors, list):
        source_errors.extend(str(error) for error in raw_errors[:5])
    elif raw_errors:
        source_errors.append(str(raw_errors))

    diagnostics = payload.get("diagnostics")
    if isinstance(diagnostics, dict):
        for source_name, diagnostic in diagnostics.items():
            if not isinstance(diagnostic, dict):
                continue
            query_errors = diagnostic.get("query_errors")
            if isinstance(query_errors, list) and query_errors:
                sample = "; ".join(str(error) for error in query_errors[:3])
                source_errors.append(
                    f"{source_name}: {len(query_errors)}টি অনুসন্ধানে সমস্যা; উদাহরণ: {sample}"
                )
    if source_errors:
        findings.append({
            "type": "job_feed_source_error",
            "url": feed_url,
            "detail": "; ".join(source_errors[:5])[:500],
        })

    raw_updated = payload.get("updated_at")
    try:
        updated = datetime.fromisoformat(str(raw_updated).replace("Z", "+00:00"))
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        age = current_time.astimezone(timezone.utc) - updated.astimezone(timezone.utc)
        if age > timedelta(hours=24):
            findings.append({"type": "job_feed_stale", "url": feed_url, "detail": f"jobs.json সর্বশেষ আপডেট: {updated.isoformat()} (২৪ ঘণ্টার বেশি পুরোনো)"})
    except (TypeError, ValueError):
        findings.append({"type": "job_feed_stale", "url": feed_url, "detail": "jobs.json-এর updated_at অনুপস্থিত বা সঠিক তারিখ নয়"})
    return findings


def add_bengali_analysis():
    priority = {'critical': 4, 'high': 3, 'medium': 2, 'low': 1}
    labels = {'critical': 'জরুরি', 'high': 'উচ্চ', 'medium': 'মাঝারি', 'low': 'কম'}
    for issue in report['issues']:
        kind = issue.get('type', '')
        title, impact, recommendation = ISSUE_GUIDANCE.get(kind, ('অজানা ধরনের সমস্যা', 'ওয়েবসাইটের কিছু অংশ ঠিকমতো কাজ নাও করতে পারে।', 'রিপোর্টের টেকনিক্যাল বিবরণ দেখে সংশ্লিষ্ট পেজ পরীক্ষা করুন।'))
        detail = str(issue.get('detail', ''))
        severity = 'medium'
        if kind in ('navigation_failed', 'empty_page', 'mobile_homepage_load_failed', 'monitor_execution_failed'):
            severity = 'critical'
        elif kind == 'page_http_error':
            match = re.search(r'\b([45]\d\d)\b', detail)
            code = int(match.group(1)) if match else 0
            severity = 'critical' if code >= 500 else 'high'
        elif kind in ('javascript_runtime_error', 'button_function_failed', 'division_filter_failed', 'mobile_menu_missing', 'quick_menu_missing', 'division_filter_missing', 'mobile_functional_test_failed', 'mobile_horizontal_overflow', 'admin_dashboard_login_missing', 'admin_dashboard_mobile_overflow', 'service_worker_unavailable', 'monitor_step_failed'):
            severity = 'high'
        elif kind in ('job_feed_unavailable', 'job_feed_empty', 'job_feed_count_mismatch', 'job_feed_expired_jobs'):
            severity = 'critical' if kind == 'job_feed_unavailable' else 'high'
        elif kind in ('job_feed_stale', 'job_feed_source_error', 'job_feed_duplicate_ids'):
            severity = 'medium'
        elif kind in ('missing_title', 'sitemap_unavailable', 'pwa_manifest_invalid'):
            severity = 'low'
        issue.update({'title_bn': title, 'severity': severity, 'severity_bn': labels[severity], 'impact_bn': impact, 'recommendation_bn': recommendation})
    if not report['issues']:
        report['analysis_bn'] = {'engine': 'rules-v1', 'severity': 'normal', 'severity_bn': 'স্বাভাবিক', 'headline': 'এই পরীক্ষায় কোনো সমস্যা পাওয়া যায়নি।', 'impact': 'পরীক্ষা করা পেজগুলো স্বাভাবিকভাবে খুলেছে এবং নির্বাচিত মোবাইল নিয়ন্ত্রণগুলো কাজ করেছে।', 'next_step': 'নিয়মিত দৈনিক পরীক্ষা চালু রাখুন।'}
        return
    highest = max(report['issues'], key=lambda issue: priority[issue['severity']])
    urgent = sum(1 for issue in report['issues'] if issue['severity'] in ('critical', 'high'))
    report['analysis_bn'] = {'engine': 'rules-v1', 'severity': highest['severity'], 'severity_bn': highest['severity_bn'], 'headline': f"{len(report['issues'])}টি সমস্যা পাওয়া গেছে; সর্বোচ্চ গুরুত্ব: {highest['severity_bn']}।", 'impact': highest['impact_bn'], 'next_step': highest['recommendation_bn'], 'urgent_count': urgent}
async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        context = await browser.new_context()
        queue = [BASE + "/", BASE + "/candidate.html", BASE + "/report.html",
                 BASE + "/about.html", BASE + "/contact.html", BASE + "/privacy.html",
                 BASE + "/terms.html"]
        # Sitemap adds published public routes where available.
        try:
            response = await context.request.get(BASE + "/sitemap.xml", timeout=15000)
            if response.ok:
                xml = await response.text()
                for loc in re.findall(r"<loc>\s*(.*?)\s*</loc>", xml, re.I):
                    u = loc.strip()
                    if urlparse(u).netloc == urlparse(BASE).netloc and u not in queue:
                        queue.append(u)
        except Exception as e:
            add_issue("sitemap_unavailable", BASE + "/sitemap.xml", e)

        seen, discovered = set(), []
        while queue and len(seen) < MAX_PAGES:
            url = queue.pop(0).split("#")[0]
            if url in seen: continue
            seen.add(url)
            if urlparse(url).path.startswith("/jobs/"):
                try:
                    await inspect_static_job_page(context, url)
                except Exception as error:
                    add_issue("navigation_failed", url, error)
                    report["pages"].append({"url": url, "error": str(error)[:400], "static_check": True})
                continue
            page = await context.new_page()
            console_errors, page_errors, bad_responses = [], [], []
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))
            page.on("response", lambda res: bad_responses.append({"status": res.status, "url": res.url})
                    if res.status >= 400 and urlparse(res.url).netloc == urlparse(BASE).netloc else None)
            try:
                response = await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                status = response.status if response else None
                await page.wait_for_timeout(1200)
                title = await page.title()
                body_text = (await page.locator("body").inner_text(timeout=5000))[:300]
                if status is None or status >= 400:
                    add_issue("page_http_error", url, status)
                if not title.strip():
                    add_issue("missing_title", url, "পেজের title পাওয়া যায়নি")
                if not body_text.strip():
                    add_issue("empty_page", url, "পেজের মূল কনটেন্ট খালি")
                for err in page_errors[:10]:
                    add_issue("javascript_runtime_error", url, err)
                for item in bad_responses[:10]:
                    add_issue("same_origin_resource_error", url, item)
                # Discover same-site links from homepage and key pages.
                if len(seen) <= 3:
                    hrefs = None
                    link_error = None
                    for attempt in range(2):
                        try:
                            await page.wait_for_load_state("domcontentloaded", timeout=5000)
                            hrefs = await page.locator("a[href]").evaluate_all("(els) => els.map(a => a.href)")
                            break
                        except Exception as error:
                            link_error = error
                            if attempt == 0:
                                await page.wait_for_timeout(400)
                    if hrefs is None:
                        add_issue("link_discovery_failed", url, link_error or "লিংক তালিকা পাওয়া যায়নি")
                    else:
                        for href in hrefs:
                            parsed = urlparse(href)
                            clean = href.split("#")[0]
                            if parsed.scheme in ("http", "https") and parsed.netloc == urlparse(BASE).netloc and clean not in seen and clean not in queue:
                                discovered.append(clean)
                report["pages"].append({"url": url, "http_status": status, "title": title,
                                        "runtime_errors": len(page_errors), "failed_resources": len(bad_responses)})
            except Exception as e:
                add_issue("navigation_failed", url, e)
                report["pages"].append({"url": url, "error": str(e)[:400]})
            finally:
                await page.close()
        for u in discovered:
            if len(queue) + len(seen) < MAX_PAGES: queue.append(u)
        # Process discovered links within the same run, up to configured limit.
        while queue and len(seen) < MAX_PAGES:
            url = queue.pop(0).split("#")[0]
            if url in seen: continue
            seen.add(url)
            if urlparse(url).path.startswith("/jobs/"):
                try:
                    await inspect_static_job_page(context, url)
                except Exception as error:
                    add_issue("navigation_failed", url, error)
                    report["pages"].append({"url": url, "error": str(error)[:400], "static_check": True})
                continue
            page = await context.new_page()
            try:
                response = await page.goto(url, wait_until="domcontentloaded", timeout=25000)
                status = response.status if response else None
                title = await page.title()
                if status is None or status >= 400: add_issue("page_http_error", url, status)
                if not title.strip(): add_issue("missing_title", url, "পেজের title পাওয়া যায়নি")
                report["pages"].append({"url": url, "http_status": status, "title": title})
            except Exception as e:
                add_issue("navigation_failed", url, e)
            finally: await page.close()
        # Functional smoke tests on a narrow mobile viewport. Only reversible UI
        # controls and a filter are exercised; forms, account and delete actions are never submitted.
        mobile_page = await context.new_page()
        try:
            await mobile_page.set_viewport_size({"width": 390, "height": 844})
            mobile_response = await mobile_page.goto(BASE + "/", wait_until="domcontentloaded", timeout=30000)
            await mobile_page.wait_for_timeout(1200)
            if mobile_response is None or mobile_response.status >= 400:
                add_issue("mobile_homepage_load_failed", BASE + "/", mobile_response.status if mobile_response else "no response")
            else:
                menu = mobile_page.locator("#menuBtn")
                if await menu.count() != 1:
                    add_issue("mobile_menu_missing", BASE + "/", "মোবাইল মেনু বাটন পাওয়া যায়নি")
                else:
                    await menu.click(timeout=5000)
                    opened = await mobile_page.evaluate("() => ({expanded: document.querySelector('#menuBtn').getAttribute('aria-expanded'), open: document.querySelector('#navlinks').classList.contains('open')})")
                    if opened["expanded"] != "true" or not opened["open"]:
                        add_issue("button_function_failed", BASE + "/", "মোবাইল নেভিগেশন মেনু খুলছে না")
                    await menu.click(timeout=5000)
                    closed = await mobile_page.evaluate("() => ({expanded: document.querySelector('#menuBtn').getAttribute('aria-expanded'), open: document.querySelector('#navlinks').classList.contains('open')})")
                    if closed["expanded"] != "false" or closed["open"]:
                        add_issue("button_function_failed", BASE + "/", "মোবাইল নেভিগেশন মেনু বন্ধ হচ্ছে না")

                quick = mobile_page.locator("#quickMenuToggle")
                if await quick.count() == 1:
                    await quick.click(timeout=5000)
                    quick_open = await mobile_page.evaluate("() => ({expanded: document.querySelector('#quickMenuToggle').getAttribute('aria-expanded'), hidden: document.querySelector('#quickPanel').hidden})")
                    if quick_open["expanded"] != "true" or quick_open["hidden"]:
                        add_issue("button_function_failed", BASE + "/", "দ্রুত মেনু বাটনে তালিকা খুলছে না")
                    await quick.click(timeout=5000)
                    quick_closed = await mobile_page.evaluate("() => ({expanded: document.querySelector('#quickMenuToggle').getAttribute('aria-expanded'), hidden: document.querySelector('#quickPanel').hidden})")
                    if quick_closed["expanded"] != "false" or not quick_closed["hidden"]:
                        add_issue("button_function_failed", BASE + "/", "দ্রুত মেনু বাটনে তালিকা বন্ধ হচ্ছে না")
                else:
                    add_issue("quick_menu_missing", BASE + "/", "দ্রুত মেনু বাটন পাওয়া যায়নি")

                division_codes = ("dhaka", "chattogram", "rajshahi", "khulna", "barishal", "sylhet", "rangpur", "mymensingh")
                for code in division_codes:
                    division = mobile_page.locator(f'[data-division="{code}"]')
                    if await division.count() != 1:
                        add_issue("division_filter_missing", BASE + "/", f"{code} বিভাগের বাটন পাওয়া যায়নি")
                        continue
                    try:
                        await division.click(timeout=7000)
                        selected = await mobile_page.evaluate(
                            "(code) => { const button = document.querySelector('[data-division=' + code + ']'); const status = document.querySelector('#divisionStatus'); return {active: button?.classList.contains('active'), statusVisible: status ? !status.hidden : false}; }",
                            code)
                        if not selected["active"] or not selected["statusVisible"]:
                            add_issue("division_filter_failed", BASE + "/", f"{code} বিভাগের বাটন ফিল্টার চালু করেনি")
                    except Exception as error:
                        add_issue("division_filter_failed", BASE + "/", f"{code}: {error}")
                overflow = await mobile_page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth + 2")
                if overflow:
                    add_issue("mobile_horizontal_overflow", BASE + "/", "মোবাইল viewport-এর চেয়ে document-এর প্রস্থ বেশি")
        except Exception as e:
            add_issue("mobile_functional_test_failed", BASE + "/", e)
        finally:
            await mobile_page.close()

        # Verify the private owner dashboard's public login shell at common phone width.
        admin_page = await context.new_page()
        try:
            await admin_page.set_viewport_size({"width": 390, "height": 844})
            admin_response = await admin_page.goto(BASE + "/site-admin.html", wait_until="domcontentloaded", timeout=20000)
            await admin_page.wait_for_timeout(500)
            if admin_response is None or admin_response.status >= 400:
                add_issue("admin_dashboard_unavailable", BASE + "/site-admin.html", admin_response.status if admin_response else "no response")
            else:
                form_state = await admin_page.evaluate(
                    "() => ({title: document.title, form: !!document.querySelector('#loginForm'), email: !!document.querySelector('#email'), password: !!document.querySelector('#password'), panel: !!document.querySelector('#loginPanel')})"
                )
                if not form_state["form"] or not form_state["email"] or not form_state["password"] or not form_state["panel"]:
                    add_issue("admin_dashboard_login_missing", BASE + "/site-admin.html", "অ্যাডমিন লগইন ফর্মের প্রয়োজনীয় অংশ পাওয়া যায়নি")
                overflow = await admin_page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth + 2")
                if overflow:
                    add_issue("admin_dashboard_mobile_overflow", BASE + "/site-admin.html", "390px viewport-এর চেয়ে অ্যাডমিন পেজের document width বেশি")
        except Exception as error:
            add_issue("admin_dashboard_unavailable", BASE + "/site-admin.html", error)
        finally:
            await admin_page.close()

        # Check installability and push/offline entry points without subscribing.
        try:
            manifest_response = await context.request.get(BASE + "/manifest.json", timeout=15000)
            if not manifest_response.ok:
                add_issue("pwa_manifest_invalid", BASE + "/manifest.json", f"HTTP {manifest_response.status}")
            else:
                manifest = await manifest_response.json()
                if not manifest.get("name") or not manifest.get("start_url") or not manifest.get("icons"):
                    add_issue("pwa_manifest_invalid", BASE + "/manifest.json", "name, start_url বা icons অনুপস্থিত")
                start_url = manifest.get("start_url", "")
                resolved_start_url = urljoin(BASE + "/", start_url) if start_url else ""
                if not resolved_start_url or urlparse(resolved_start_url).netloc != urlparse(BASE).netloc:
                    add_issue("pwa_manifest_invalid", BASE + "/manifest.json", "start_url সাইটের নিজস্ব ঠিকানার মধ্যে থাকতে হবে")
                for icon in manifest.get("icons", []):
                    icon_src = icon.get("src") if isinstance(icon, dict) else None
                    if not icon_src:
                        add_issue("pwa_icon_missing", BASE + "/manifest.json", "একটি icon entry-তে src অনুপস্থিত")
                        continue
                    icon_url = urljoin(BASE + "/", icon_src)
                    if urlparse(icon_url).netloc != urlparse(BASE).netloc:
                        add_issue("pwa_icon_missing", icon_url, "Manifest icon অবশ্যই সাইটের নিজস্ব উৎস থেকে আসতে হবে")
                        continue
                    try:
                        icon_response = await context.request.get(icon_url, timeout=10000)
                        content_type = icon_response.headers.get("content-type", "").lower()
                        if not icon_response.ok or not content_type.startswith("image/"):
                            add_issue("pwa_icon_missing", icon_url, f"HTTP {icon_response.status}; content-type={content_type or 'missing'}")
                    except Exception as icon_error:
                        add_issue("pwa_icon_missing", icon_url, icon_error)
        except Exception as error:
            add_issue("pwa_manifest_invalid", BASE + "/manifest.json", error)
        try:
            worker_response = await context.request.get(BASE + "/sw.js", timeout=15000)
            worker_source = await worker_response.text() if worker_response.ok else ""
            if not worker_response.ok or "addEventListener('push'" not in worker_source or "addEventListener('notificationclick'" not in worker_source:
                add_issue("service_worker_unavailable", BASE + "/sw.js", "HTTP error অথবা push/click handler অনুপস্থিত")
        except Exception as error:
            add_issue("service_worker_unavailable", BASE + "/sw.js", error)

        # Verify the published job feed as well as the page shell.
        try:
            feed_response = await context.request.get(BASE + "/jobs.json", timeout=15000)
            if not feed_response.ok:
                add_issue("job_feed_unavailable", BASE + "/jobs.json", f"HTTP {feed_response.status}")
            else:
                feed_payload = await feed_response.json()
                for finding in inspect_job_feed(feed_payload):
                    add_issue(finding["type"], finding["url"], finding["detail"])
        except Exception as error:
            add_issue("job_feed_unavailable", BASE + "/jobs.json", error)

        await browser.close()
    if report["issues"]: report["status"] = "needs_attention"
    add_bengali_analysis()
    os.makedirs("monitor-report", exist_ok=True)
    with open("monitor-report/report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    analysis = report.get('analysis_bn', {})
    summary = [f"# চাকরির খবর — দৈনিক ওয়েবসাইট পরীক্ষা",
               f"- সময় (UTC): {report['checked_at']}", f"- অবস্থা: {report['status']}",
               f"- পরীক্ষা করা পেজ: {len(report['pages'])}", f"- পাওয়া সমস্যা: {len(report['issues'])}",
               f"- বাংলা বিশ্লেষণ: {analysis.get('headline', '')}",
               f"- পরবর্তী করণীয়: {analysis.get('next_step', '')}", ""]
    for issue in report['issues']:
        summary.append(f"- **{issue.get('title_bn', issue['type'])} ({issue.get('severity_bn', 'মাঝারি')})** — {issue['url']} — {issue['detail']}")
        summary.append(f"  - প্রভাব: {issue.get('impact_bn', '')}")
        summary.append(f"  - করণীয়: {issue.get('recommendation_bn', '')}")
    with open("monitor-report/report.md", "w", encoding="utf-8") as f:
        f.write("\n".join(summary) + "\n")
    print(json.dumps({"status": report["status"], "pages": len(report["pages"]), "issues": report["issues"]}, ensure_ascii=False))
    if report["issues"]: sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
