from __future__ import annotations

import json
import re
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        pass


def number_from_text(value: str) -> int:
    digits = value.translate(BANGLA_DIGITS)
    match = re.search(r"\d+", digits)
    if not match:
        raise AssertionError(f"No number found in text: {value!r}")
    return int(match.group())


class HomepageBrowserSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        handler = partial(QuietHandler, directory=str(ROOT))
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.server_thread = threading.Thread(
            target=cls.server.serve_forever, daemon=True
        )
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

    def open_homepage(self, english: bool = False):
        context = self.browser.new_context(service_workers="block")
        if english:
            context.add_init_script(
                "localStorage.setItem('chakri-language', 'en');"
            )
        page = context.new_page()
        page.route("**/rest/v1/**", lambda route: route.abort())
        page_errors: list[str] = []
        network_errors: list[str] = []
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        page.on("console", lambda message: network_errors.append("console: " + message.text) if message.type == "error" else None)
        page.on("requestfailed", lambda request: network_errors.append("request failed: " + request.url + " :: " + str(request.failure)))
        page.goto(f"{self.base_url}/index.html", wait_until="domcontentloaded")
        try:
            page.wait_for_function(
                """(() => {
                  const status = document.querySelector('#feedStatus')?.textContent || '';
                  return status.includes(' notices') || status.includes('বিজ্ঞপ্তি') ||
                    status.includes('could not be loaded') || status.includes('লোড হচ্ছে না');
                })()""",
                timeout=20000,
            )
        except Exception as error:
            status = page.locator("#feedStatus").inner_text()
            raise AssertionError(
                f"Job feed did not finish. language={page.locator('html').get_attribute('lang')}; "
                f"status={status!r}; page_errors={page_errors}; network_errors={network_errors}"
            ) from error
        status = page.locator("#feedStatus").inner_text()
        if "notices" not in status and "বিজ্ঞপ্তি" not in status:
            page_errors.append("Job feed error state: " + status + " | " + " | ".join(network_errors))
        return context, page, page_errors

    def test_bengali_homepage_loads_job_data_and_division_filters(self) -> None:
        context, page, page_errors = self.open_homepage(english=False)
        expected_total = json.loads((ROOT / "jobs.json").read_text(encoding="utf-8"))["count"]
        try:
            self.assertEqual(page.locator("html").get_attribute("lang"), "bn")
            self.assertEqual(number_from_text(page.locator("#filterAll").inner_text()), expected_total)
            self.assertEqual(page.locator("#jobList .priority-job").count(), 5)

            division_counts = [
                number_from_text(page.locator(f"#count-{key}").inner_text())
                for key in (
                    "dhaka", "chattogram", "rajshahi", "khulna",
                    "barishal", "sylhet", "rangpur", "mymensingh", "unknown",
                )
            ]
            self.assertEqual(sum(division_counts), expected_total)

            page.locator('[data-division="dhaka"]').click()
            self.assertGreater(number_from_text(page.locator("#resultCount").inner_text()), 0)
            page.locator('[data-division="unknown"]').click()
            self.assertGreater(number_from_text(page.locator("#resultCount").inner_text()), 0)
            self.assertEqual(page_errors, [], f"Uncaught JavaScript errors: {page_errors}")
        finally:
            context.close()

    def test_english_language_saved_before_startup_does_not_break_job_loading(self) -> None:
        context, page, page_errors = self.open_homepage(english=True)
        expected_total = json.loads((ROOT / "jobs.json").read_text(encoding="utf-8"))["count"]
        try:
            self.assertEqual(page.locator("html").get_attribute("lang"), "en")
            self.assertIn("All jobs", page.locator("#filterAll").inner_text())
            self.assertEqual(number_from_text(page.locator("#filterAll").inner_text()), expected_total)
            self.assertEqual(page.locator("#jobList .priority-job").count(), 5)
            self.assertGreater(number_from_text(page.locator("#count-dhaka").inner_text()), 0)
            self.assertEqual(page_errors, [], f"Uncaught JavaScript errors: {page_errors}")
        finally:
            context.close()


if __name__ == "__main__":
    unittest.main()
