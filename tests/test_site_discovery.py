from __future__ import annotations

import importlib.util
import json
import re
import unittest
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[1]
SITE = "https://chakrir-khobor.pages.dev"


class SiteDiscoveryTests(unittest.TestCase):
    def test_robots_allows_public_crawling_and_points_to_sitemap(self):
        robots = (ROOT / "robots.txt").read_text(encoding="utf-8")
        self.assertRegex(robots, r"(?mi)^User-agent:\s*\*\s*$")
        self.assertRegex(robots, r"(?mi)^Allow:\s*/\s*$")
        self.assertIn(f"Sitemap: {SITE}/sitemap.xml", robots)
        self.assertNotRegex(robots, r"(?mi)^Disallow:\s*/\s*$")

    def test_pwa_manifest_includes_raster_any_and_maskable_icons(self):
        manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
        icons = manifest.get("icons", [])
        self.assertTrue(any(icon.get("src") == "./app-icon-192.png" and icon.get("sizes") == "192x192" and icon.get("purpose") == "any" for icon in icons))
        self.assertTrue(any(icon.get("src") == "./app-icon-512.png" and icon.get("sizes") == "512x512" and icon.get("purpose") == "any" for icon in icons))
        self.assertTrue(any(icon.get("src") == "./app-icon-512-maskable.png" and icon.get("sizes") == "512x512" and icon.get("purpose") == "maskable" for icon in icons))

    def test_generated_job_archives_keep_the_ai_assistant(self):
        spec = importlib.util.spec_from_file_location(
            "generate_job_pages_for_ai_test", ROOT / "scripts" / "generate_job_pages.py"
        )
        self.assertIsNotNone(spec)
        generator = importlib.util.module_from_spec(spec)
        self.assertIsNotNone(spec.loader)
        spec.loader.exec_module(generator)

        jobs = [
            {"id": f"government-test-{index}", "title": f"পরীক্ষামূলক পদ {index}", "category": "government"}
            for index in range(5)
        ]
        generated_pages = (
            generator.render_archive(jobs),
            generator.render_category_archive(jobs, "government"),
        )
        for page in generated_pages:
            self.assertIn('<link rel="stylesheet" href="./assets/ai-assistant.css">', page)
            self.assertIn('<script src="./assets/ai-assistant.js" defer></script>', page)

    def test_sitemap_is_valid_xml_and_uses_only_this_site(self):
        sitemap = ET.parse(ROOT / "sitemap.xml")
        namespace = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locations = [
            node.text
            for node in sitemap.findall(".//sm:loc", namespace)
            if node.text
        ]
        self.assertTrue(locations, "Sitemap must contain at least one URL")
        self.assertEqual(len(locations), len(set(locations)), "Sitemap URLs must be unique")
        for url in locations:
            parsed = urlparse(url)
            self.assertEqual(parsed.scheme, "https")
            self.assertEqual(parsed.netloc, "chakrir-khobor.pages.dev")
            self.assertNotIn("?", parsed.query)

    def test_public_information_pages_use_canonical_extensionless_internal_links(self):
        alias_pattern = re.compile(
            r"""href=["'](?:\./)?(?:about|contact|privacy|terms|report|career-guide|company-jobs|candidate)\.html(?:[?#][^"']*)?["']""",
            re.I,
        )
        pages = (
            "index.html",
            "about.html",
            "contact.html",
            "privacy.html",
            "terms.html",
            "report.html",
            "career-guide.html",
            "company-jobs.html",
            "candidate.html",
            "admin-reports.html",
            "employer-dashboard.html",
        )
        for page_name in pages:
            page_html = (ROOT / page_name).read_text(encoding="utf-8")
            self.assertIsNone(
                alias_pattern.search(page_html),
                f"{page_name} contains an internal link to a redirect alias",
            )

    def test_every_sitemap_page_exists_in_repository(self):
        sitemap = ET.parse(ROOT / "sitemap.xml")
        namespace = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        route_files = {
            "/": "index.html",
            "/all-jobs": "all-jobs.html",
            "/government-jobs": "government-jobs.html",
            "/private-jobs": "private-jobs.html",
            "/career-guide": "career-guide.html",
            "/company-jobs": "company-jobs.html",
            "/about": "about.html",
            "/contact": "contact.html",
            "/report": "report.html",
            "/privacy": "privacy.html",
            "/terms": "terms.html",
            "/cv-builder": "cv-builder.html",
            "/skill-test": "skill-test.html",
            "/salary-guide": "salary-guide.html",
        }
        for node in sitemap.findall(".//sm:loc", namespace):
            url = node.text or ""
            path = urlparse(url).path or "/"
            if path.startswith("/jobs/"):
                local = ROOT / path.lstrip("/") / "index.html"
            else:
                local_name = route_files.get(path, path.lstrip("/"))
                local = ROOT / local_name
            self.assertTrue(local.is_file(), f"Sitemap URL has no matching file: {url} -> {local}")

    def test_job_detail_pages_use_verified_indexability_and_jobposting_rules(self):
        from scripts.generate_job_pages import (
            build_job_posting_jsonld,
            has_substantive_details,
        )

        feed = json.loads((ROOT / "jobs.json").read_text(encoding="utf-8"))
        jobs = feed.get("jobs", [])
        pages = sorted((ROOT / "jobs").glob("*/index.html"))
        self.assertEqual(len(pages), len(jobs), "Every current job must have one generated detail page")
        current_indexable = 0
        for job in jobs:
            raw = str(job.get("id") or job.get("job_code") or job.get("source_url") or "job").lower()
            slug = re.sub(r"[^a-z0-9]+", "-", raw).strip("-")[:140] or "job"
            page_html = (ROOT / "jobs" / slug / "index.html").read_text(encoding="utf-8")
            self.assertIn('rel="canonical"', page_html)
            if job.get("source_name") == "Teletalk Alljobs":
                self.assertIn("অনলাইন আবেদন পোর্টাল", page_html)
                self.assertIn("Teletalk-এর অফিসিয়াল বিজ্ঞপ্তি", page_html)
            else:
                self.assertIn("মূল উৎসে সম্পূর্ণ বিজ্ঞপ্তি দেখুন", page_html)
            self.assertIn('<a href="/all-jobs">সব চাকরি</a>', page_html)
            if has_substantive_details(job):
                current_indexable += 1
                self.assertIn('<meta name="robots" content="index,follow">', page_html)
            else:
                self.assertIn('<meta name="robots" content="noindex,follow">', page_html)

            expected_jsonld = build_job_posting_jsonld(job, slug)
            if expected_jsonld is None:
                self.assertNotIn('"@type":"JobPosting"', page_html.replace(" ", ""))
            else:
                match = re.search(
                    r'<script type="application/ld\+json">(.*?)</script>',
                    page_html,
                    flags=re.S,
                )
                self.assertIsNotNone(match, f"Verified JobPosting schema missing: {slug}")
                actual_jsonld = json.loads(match.group(1))
                self.assertEqual(actual_jsonld, json.loads(expected_jsonld))
                self.assertEqual(actual_jsonld["@type"], "JobPosting")

    def test_substantive_job_details_can_become_indexable(self):
        from scripts.generate_job_pages import has_substantive_details

        self.assertTrue(has_substantive_details({
            "description": "A detailed role description with duties, scope, and day-to-day responsibilities. " * 4,
        }))
        self.assertTrue(has_substantive_details({
            "qualification": "Relevant degree and professional certification required, with the stated subject area and grade. " * 2,
            "experience": "At least two years of directly relevant experience in the specified field and responsibilities. " * 2,
        }))
        self.assertFalse(has_substantive_details({"salary": "25000", "location": "Dhaka"}))

    def test_sitemap_excludes_noindex_job_detail_pages(self):
        from scripts.generate_job_pages import has_substantive_details

        feed = json.loads((ROOT / "jobs.json").read_text(encoding="utf-8"))
        sitemap = ET.parse(ROOT / "sitemap.xml")
        namespace = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locations = {
            node.text for node in sitemap.findall(".//sm:loc", namespace) if node.text
        }
        for job in feed.get("jobs", []):
            raw = str(job.get("id") or job.get("job_code") or job.get("source_url") or "job").lower()
            slug = re.sub(r"[^a-z0-9]+", "-", raw).strip("-")[:140] or "job"
            url = f"{SITE}/jobs/{slug}/"
            if has_substantive_details(job):
                self.assertIn(url, locations, f"Detailed job must be in sitemap: {url}")
            else:
                self.assertNotIn(url, locations, f"Thin job detail must stay out of sitemap: {url}")

    def test_all_jobs_archive_is_static_and_links_every_current_job_page(self):
        feed = json.loads((ROOT / "jobs.json").read_text(encoding="utf-8"))
        archive = (ROOT / "all-jobs.html").read_text(encoding="utf-8")
        homepage = (ROOT / "index.html").read_text(encoding="utf-8")
        sitemap = ET.parse(ROOT / "sitemap.xml")
        namespace = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locations = {
            node.text for node in sitemap.findall(".//sm:loc", namespace) if node.text
        }
        self.assertIn('rel="canonical" href="https://chakrir-khobor.pages.dev/all-jobs"', archive)
        self.assertIn('<meta name="robots" content="index,follow">', archive)
        self.assertIn('href="./all-jobs"', homepage)
        self.assertIn(f"{SITE}/all-jobs", locations)
        links = set(re.findall(r'href="/jobs/([^/]+)/"', archive))
        expected = set()
        for job in feed.get("jobs", []):
            raw = str(job.get("id") or job.get("job_code") or job.get("source_url") or "job").lower()
            slug = re.sub(r"[^a-z0-9]+", "-", raw).strip("-")[:140] or "job"
            expected.add(slug)
        self.assertEqual(links, expected, "The static archive must link every current job detail page")

    def test_service_worker_does_not_cache_dynamic_json_or_xml(self):
        worker = (ROOT / "sw.js").read_text(encoding="utf-8")
        self.assertIn(r"if(/\.(json|xml)$/i.test(url.pathname))return;", worker)
        cache_version = re.search(r"const CACHE_NAME='chakrir-khobor-shell-v(\d+)';", worker)
        self.assertIsNotNone(cache_version, "Service worker must use a versioned shell cache")
        self.assertGreaterEqual(int(cache_version.group(1)), 79)
        self.assertIn("'./all-jobs.html'", worker)

        homepage = (ROOT / "index.html").read_text(encoding="utf-8")
        worker_manifest = re.search(r"'\./manifest\.json\?v=(\d+)'", worker)
        homepage_manifest = re.search(r'href="\./manifest\.json\?v=(\d+)"', homepage)
        self.assertIsNotNone(worker_manifest, "Service worker must precache the current manifest")
        self.assertIsNotNone(homepage_manifest, "Homepage must reference a versioned manifest")
        self.assertEqual(worker_manifest.group(1), homepage_manifest.group(1))
        self.assertEqual(worker_manifest.group(1), "6")


    def test_ads_txt_publisher_matches_the_single_adsense_loader(self):
        ads = (ROOT / "ads.txt").read_text(encoding="utf-8").strip()
        self.assertEqual(
            ads,
            "google.com, pub-3067558202989023, DIRECT, f08c47fec0942fa0",
        )
        homepage = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertEqual(
            len(re.findall(r"adsbygoogle\.js\?client=ca-pub-3067558202989023", homepage)),
            1,
        )


    def test_homepage_sitemap_lastmod_tracks_job_feed_update(self):
        feed = json.loads((ROOT / "jobs.json").read_text(encoding="utf-8"))
        updated_at = datetime.fromisoformat(
            str(feed["updated_at"]).replace("Z", "+00:00")
        )
        if updated_at.tzinfo is None:
            updated_at = updated_at.replace(tzinfo=timezone.utc)
        expected = updated_at.astimezone(ZoneInfo("Asia/Dhaka")).date().isoformat()

        sitemap = ET.parse(ROOT / "sitemap.xml")
        namespace = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        homepage = next(
            node for node in sitemap.findall(".//sm:url", namespace)
            if node.findtext("sm:loc", namespaces=namespace) == f"{SITE}/"
        )
        self.assertEqual(
            homepage.findtext("sm:lastmod", namespaces=namespace),
            expected,
            "Homepage lastmod must reflect the latest job-feed update in Bangladesh time",
        )


if __name__ == "__main__":
    unittest.main()
