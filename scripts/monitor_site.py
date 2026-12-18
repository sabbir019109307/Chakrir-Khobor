#!/usr/bin/env python3
"""Daily public-site smoke monitor for Chakrir Khobor."""
import asyncio, json, os, re, sys
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse
from playwright.async_api import async_playwright

BASE = os.getenv("SITE_URL", "https://chakrir-khobor.pages.dev").rstrip("/")
MAX_PAGES = int(os.getenv("MAX_PAGES", "25"))
report = {"site": BASE, "checked_at": datetime.now(timezone.utc).isoformat(), "status": "ok", "pages": [], "issues": []}

def add_issue(kind, url, detail):
    report["issues"].append({"type": kind, "url": url, "detail": str(detail)[:500]})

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
                for loc in re.findall(r"<loc>\\s*(.*?)\\s*</loc>", xml, re.I):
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
                    hrefs = await page.locator("a[href]").evaluate_all("(els) => els.map(a => a.href)")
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
        await browser.close()
    if report["issues"]: report["status"] = "needs_attention"
    os.makedirs("monitor-report", exist_ok=True)
    with open("monitor-report/report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    summary = [f"# চাকরির খবর — দৈনিক ওয়েবসাইট পরীক্ষা",
               f"- সময় (UTC): {report['checked_at']}", f"- অবস্থা: {report['status']}",
               f"- পরীক্ষা করা পেজ: {len(report['pages'])}", f"- পাওয়া সমস্যা: {len(report['issues'])}", ""]
    for issue in report["issues"]:
        summary.append(f"- **{issue['type']}** — {issue['url']} — {issue['detail']}")
    with open("monitor-report/report.md", "w", encoding="utf-8") as f:
        f.write("\\n".join(summary) + "\\n")
    print(json.dumps({"status": report["status"], "pages": len(report["pages"]), "issues": report["issues"]}, ensure_ascii=False))
    if report["issues"]: sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
