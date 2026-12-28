from __future__ import annotations

import importlib.util
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]

MONITOR_SPEC = importlib.util.spec_from_file_location("monitor_site", ROOT / "scripts" / "monitor_site.py")
if MONITOR_SPEC is None or MONITOR_SPEC.loader is None:
    raise RuntimeError("Could not load scripts/monitor_site.py for tests")
monitor_site = importlib.util.module_from_spec(MONITOR_SPEC)
MONITOR_SPEC.loader.exec_module(monitor_site)
PUBLIC_PAGES = [
    "index.html",
    "all-jobs.html",
    "government-jobs.html",
    "private-jobs.html",
    "application-tracker.html",
    "career-guide.html",
    "company-jobs.html",
    "about.html",
    "contact.html",
    "cv-builder.html",
    "privacy.html",
    "report.html",
    "salary-guide.html",
    "skill-test.html",
    "terms.html",
    "candidate.html",
]
AI_ASSISTANT_PAGES = {
    "index.html", "all-jobs.html", "government-jobs.html", "private-jobs.html",
    "application-tracker.html", "candidate.html", "career-guide.html",
    "company-jobs.html", "about.html", "contact.html", "cv-builder.html",
    "skill-test.html", "salary-guide.html",
}


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        pass


class DailySiteMonitorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        handler = partial(QuietHandler, directory=str(ROOT))
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.server_thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.server_thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(headless=True)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.browser.close()
        cls.playwright.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.server_thread.join(timeout=3)

    def test_all_public_pages_load_without_uncaught_javascript_errors(self) -> None:
        failures: list[str] = []
        context = self.browser.new_context(service_workers="block")
        try:
            for path in PUBLIC_PAGES:
                page = context.new_page()
                page_errors: list[str] = []
                page.on("pageerror", lambda error, target=page_errors: target.append(str(error)))
                # Keep this local smoke test deterministic: the company submission
                # page loads Supabase from a third-party CDN synchronously. The form
                # integration itself is exercised elsewhere; mock only the CDN
                # bootstrap here so a blocked CI network cannot stall DOMContentLoaded.
                if path == "company-jobs.html":
                    page.route(
                        "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.95.0",
                        lambda route: route.fulfill(
                            status=200,
                            content_type="application/javascript",
                            body="window.supabase = { createClient: () => ({ from: () => ({ insert: async () => ({ error: null }) }) }) };",
                        ),
                    )
                try:
                    response = page.goto(f"{self.base_url}/{path}", wait_until="domcontentloaded", timeout=30000)
                    if response is None or response.status != 200:
                        failures.append(f"{path}: HTTP {response.status if response else 'no response'}")
                    title = page.title().strip()
                    if not title:
                        failures.append(f"{path}: page title is empty")
                    page.wait_for_timeout(350)
                    if path in AI_ASSISTANT_PAGES and page.locator("#ckAiLauncher").count() != 1:
                        failures.append(f"{path}: AI assistant launcher is missing")
                    if page_errors:
                        failures.append(f"{path}: JavaScript error: {' | '.join(page_errors)}")
                except Exception as error:
                    failures.append(f"{path}: could not load: {error}")
                finally:
                    page.close()
        finally:
            context.close()
        self.assertEqual(failures, [], "Daily website monitor found problems:\\n" + "\\n".join(failures))

    def test_homepage_menu_and_job_filters_are_interactive(self) -> None:
        context = self.browser.new_context(viewport={"width": 390, "height": 844}, service_workers="block")
        page = context.new_page()
        page.route("**/rest/v1/**", lambda route: route.abort())
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            response = page.goto(f"{self.base_url}/index.html", wait_until="domcontentloaded")
            self.assertIsNotNone(response)
            self.assertEqual(response.status, 200)
            page.locator("#menuBtn").click()
            self.assertEqual(page.locator("#menuBtn").get_attribute("aria-expanded"), "true")
            page.locator("#menuBtn").click()
            self.assertEqual(page.locator("#menuBtn").get_attribute("aria-expanded"), "false")
            page.locator("#filterGov").click()
            self.assertGreater(page.locator("#resultCount").inner_text().strip(), "")
            page.locator("#filterPrivate").click()
            self.assertGreater(page.locator("#resultCount").inner_text().strip(), "")
            page.locator("#filterAll").click()
            page.locator('[data-division="mymensingh"]').click()
            self.assertGreater(page.locator("#resultCount").inner_text().strip(), "")
            page.locator("#ckAiLauncher").wait_for()
            page.evaluate("document.documentElement.lang = 'en'")
            page.wait_for_function("document.querySelector('#ckAiLauncher')?.textContent.includes('AI assistant')")
            self.assertIn("AI assistant", page.locator("#ckAiLauncher").inner_text())
            page.evaluate("document.documentElement.lang = 'bn'")
            page.wait_for_function("document.querySelector('#ckAiLauncher')?.textContent.includes('AI সহকারী')")
            self.assertIn("AI সহকারী", page.locator("#ckAiLauncher").inner_text())
            self.assertEqual(errors, [], "Homepage JavaScript errors: " + " | ".join(errors))
        finally:
            context.close()


    def test_all_eight_division_filters_stay_on_homepage_and_match_counts(self) -> None:
        context = self.browser.new_context(viewport={"width": 390, "height": 844}, service_workers="block")
        page = context.new_page()
        page.route("**/rest/v1/**", lambda route: route.abort())
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        divisions = ["dhaka", "chattogram", "rajshahi", "khulna", "barishal", "sylhet", "rangpur", "mymensingh"]
        try:
            response = page.goto(f"{self.base_url}/index.html", wait_until="domcontentloaded")
            self.assertIsNotNone(response)
            self.assertEqual(response.status, 200)
            for division in divisions:
                button = page.locator(f'[data-division="{division}"]')
                self.assertTrue(button.is_visible(), f"{division} division button is not visible")
                button.click()
                self.assertEqual(page.url, f"{self.base_url}/index.html", f"{division} unexpectedly navigated away")
                self.assertIn("active", button.get_attribute("class") or "")
                expected = page.locator(f"#count-{division}").inner_text().split()[0]
                result_text = page.locator("#resultCount").inner_text()
                import re
                actual_match = re.search(r"([0-9০-৯]+)", result_text)
                expected_match = re.search(r"([0-9০-৯]+)", expected)
                self.assertIsNotNone(actual_match, f"{division} result count is missing")
                self.assertIsNotNone(expected_match, f"{division} division count is missing")
                translate_digits = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
                self.assertEqual(actual_match.group(1).translate(translate_digits), expected_match.group(1).translate(translate_digits), f"{division} result count does not match its division count")
            page.locator("#clearDivision").click()
            self.assertEqual(page.locator("#jobsTitle").inner_text(), "সর্বশেষ নিয়োগ বিজ্ঞপ্তি")
            self.assertEqual(page.url, f"{self.base_url}/index.html")
            self.assertEqual(errors, [], "Division filter JavaScript errors: " + " | ".join(errors))
        finally:
            context.close()

    def test_monitor_adds_bengali_severity_impact_and_recommendation(self) -> None:
        monitor_site.report = {
            "issues": [{
                "type": "javascript_runtime_error",
                "url": "https://chakrir-khobor.pages.dev/",
                "detail": "ReferenceError: example is not defined",
            }]
        }
        monitor_site.add_bengali_analysis()
        issue = monitor_site.report["issues"][0]
        self.assertEqual(issue["severity"], "high")
        self.assertIn("JavaScript", issue["title_bn"])
        self.assertTrue(issue["impact_bn"])
        self.assertTrue(issue["recommendation_bn"])
        self.assertIn("1টি সমস্যা", monitor_site.report["analysis_bn"]["headline"])

    def test_monitor_classifies_mobile_and_pwa_issues_in_bengali(self) -> None:
        monitor_site.report = {
            "issues": [
                {"type": "mobile_horizontal_overflow", "url": "https://chakrir-khobor.pages.dev/", "detail": "overflow"},
                {"type": "service_worker_unavailable", "url": "https://chakrir-khobor.pages.dev/sw.js", "detail": "missing"},
                {"type": "pwa_manifest_invalid", "url": "https://chakrir-khobor.pages.dev/manifest.json", "detail": "invalid"},
            ]
        }
        monitor_site.add_bengali_analysis()
        issues = monitor_site.report["issues"]
        self.assertEqual(issues[0]["severity"], "high")
        self.assertEqual(issues[1]["severity"], "high")
        self.assertEqual(issues[2]["severity"], "low")
        self.assertTrue(all(issue.get("title_bn") and issue.get("impact_bn") and issue.get("recommendation_bn") for issue in issues))

    def test_monitor_classifies_admin_dashboard_mobile_issues_in_bengali(self) -> None:
        monitor_site.report = {
            "issues": [
                {"type": "admin_dashboard_login_missing", "url": "https://chakrir-khobor.pages.dev/site-admin.html", "detail": "login form missing"},
                {"type": "admin_dashboard_mobile_overflow", "url": "https://chakrir-khobor.pages.dev/site-admin.html", "detail": "scroll width 430"},
            ]
        }
        monitor_site.add_bengali_analysis()
        issues = monitor_site.report["issues"]
        self.assertEqual(issues[0]["severity"], "high")
        self.assertEqual(issues[1]["severity"], "high")
        self.assertIn("অ্যাডমিন", issues[0]["title_bn"])
        self.assertTrue(all(issue.get("impact_bn") and issue.get("recommendation_bn") for issue in issues))

    def test_monitor_classifies_link_discovery_failure_as_medium_in_bengali(self) -> None:
        monitor_site.report = {
            "issues": [{
                "type": "link_discovery_failed",
                "url": "https://chakrir-khobor.pages.dev/",
                "detail": "Execution context was destroyed during link discovery",
            }]
        }
        monitor_site.add_bengali_analysis()
        issue = monitor_site.report["issues"][0]
        self.assertEqual(issue["severity"], "medium")
        self.assertIn("লিংক", issue["title_bn"])
        self.assertTrue(issue["impact_bn"])
        self.assertTrue(issue["recommendation_bn"])

    def test_monitor_classifies_missing_pwa_icon_in_bengali(self) -> None:
        monitor_site.report = {
            "issues": [{
                "type": "pwa_icon_missing",
                "url": "https://chakrir-khobor.pages.dev/app-icon-192.png",
                "detail": "HTTP 404",
            }]
        }
        monitor_site.add_bengali_analysis()
        issue = monitor_site.report["issues"][0]
        self.assertEqual(issue["severity"], "medium")
        self.assertIn("আইকন", issue["title_bn"])
        self.assertTrue(issue["impact_bn"])
        self.assertTrue(issue["recommendation_bn"])

    def test_monitor_reports_normal_when_no_issues_exist(self) -> None:
        monitor_site.report = {"issues": []}
        monitor_site.add_bengali_analysis()
        self.assertEqual(monitor_site.report["analysis_bn"]["severity"], "normal")
        self.assertIn("কোনো সমস্যা", monitor_site.report["analysis_bn"]["headline"])

    def test_job_feed_monitor_detects_upstream_teletalk_errors(self) -> None:
        findings = monitor_site.inspect_job_feed(
            {
                "updated_at": "2026-12-20T00:00:00+00:00",
                "count": 1,
                "jobs": [{"id": "job-1", "deadline": "2026-12-31", "title": "অফিস সহায়ক"}],
                "errors": ["published jobs API: HTTPError: 502 Server Error"],
            },
            now=monitor_site.datetime(2026, 12, 20, 1, 0, tzinfo=monitor_site.timezone.utc),
        )
        self.assertEqual([item["type"] for item in findings], ["job_feed_source_error"])
        monitor_site.report = {"issues": findings}
        monitor_site.add_bengali_analysis()
        self.assertIn("উৎসে সমস্যা", monitor_site.report["issues"][0]["title_bn"])
        self.assertEqual(monitor_site.report["issues"][0]["severity"], "medium")

    def test_job_feed_monitor_detects_partial_district_search_errors(self) -> None:
        findings = monitor_site.inspect_job_feed(
            {
                "updated_at": "2026-12-20T00:00:00+00:00",
                "count": 1,
                "jobs": [{"id": "job-1", "deadline": "2026-12-31"}],
                "errors": [],
                "diagnostics": {
                    "teletalk_api": {
                        "successful_searches": 9,
                        "query_errors": ["(default search): HTTPError: 502"],
                    }
                },
            },
            now=monitor_site.datetime(2026, 12, 20, 1, 0, tzinfo=monitor_site.timezone.utc),
        )
        self.assertEqual([item["type"] for item in findings], ["job_feed_source_error"])
        self.assertIn("teletalk_api", findings[0]["detail"])

    def test_job_feed_monitor_detects_count_duplicates_and_expired_jobs(self) -> None:
        findings = monitor_site.inspect_job_feed(
            {
                "updated_at": "2026-12-20T00:00:00+00:00",
                "count": 3,
                "jobs": [
                    {"id": "same-id", "title": "মেয়াদ শেষ চাকরি", "deadline": "2026-12-19"},
                    {"id": "same-id", "title": "ডুপ্লিকেট চাকরি", "deadline": "2026-12-31"},
                ],
                "errors": [],
            },
            now=monitor_site.datetime(2026, 12, 20, 1, 0, tzinfo=monitor_site.timezone.utc),
        )
        self.assertEqual(
            {item["type"] for item in findings},
            {"job_feed_count_mismatch", "job_feed_duplicate_ids", "job_feed_expired_jobs"},
        )

    def test_job_feed_monitor_detects_stale_feed(self) -> None:
        findings = monitor_site.inspect_job_feed(
            {
                "updated_at": "2026-12-18T00:00:00+00:00",
                "count": 1,
                "jobs": [{"id": "job-1", "deadline": "2026-12-31"}],
                "errors": [],
            },
            now=monitor_site.datetime(2026, 12, 20, 1, 0, tzinfo=monitor_site.timezone.utc),
        )
        self.assertIn("job_feed_stale", {item["type"] for item in findings})

    def test_job_feed_monitor_accepts_healthy_feed(self) -> None:
        findings = monitor_site.inspect_job_feed(
            {
                "updated_at": "2026-12-20T00:00:00+00:00",
                "count": 1,
                "jobs": [{"id": "job-1", "deadline": "2026-12-31"}],
                "errors": [],
            },
            now=monitor_site.datetime(2026, 12, 20, 1, 0, tzinfo=monitor_site.timezone.utc),
        )
        self.assertEqual(findings, [])

    def test_report_form_has_required_fields_and_submit_control(self) -> None:
        context = self.browser.new_context(service_workers="block")
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            response = page.goto(f"{self.base_url}/report.html", wait_until="domcontentloaded")
            self.assertIsNotNone(response)
            self.assertEqual(response.status, 200)
            self.assertTrue(page.locator("#reportForm").is_visible())
            self.assertTrue(page.locator("#reportType").is_visible())
            self.assertTrue(page.locator("#submitBtn").is_visible())
            self.assertEqual(errors, [], "Report page JavaScript errors: " + " | ".join(errors))
        finally:
            context.close()


if __name__ == "__main__":
    unittest.main()
