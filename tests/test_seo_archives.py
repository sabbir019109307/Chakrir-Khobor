import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import generate_job_pages
from scripts import update_sitemap


class SEOArchiveTests(unittest.TestCase):
    def setUp(self):
        self.jobs = []
        for i in range(5):
            self.jobs.append({
                "id": f"gov-{i}", "title": f"সরকারি পদ {i}",
                "organization": "বাংলাদেশ সরকারি দপ্তর", "category": "government",
                "deadline": "2027-01-20", "source_url": "https://example.gov.bd/circular",
            })
            self.jobs.append({
                "id": f"private-{i}", "title": f"বেসরকারি পদ {i}",
                "organization": "বাংলাদেশ কোম্পানি", "category": "private",
                "deadline": "2027-01-25", "source_url": "https://example.com/careers",
            })

    def test_government_archive_contains_only_government_notices(self):
        page = generate_job_pages.render_category_archive(self.jobs, "government")
        self.assertIn("<title>সরকারি চাকরির খবর", page)
        self.assertIn('href="https://chakrir-khobor.pages.dev/government-jobs"', page)
        self.assertIn("সরকারি পদ 0", page)
        self.assertNotIn("বেসরকারি পদ 0", page)
        self.assertIn('name="robots" content="index,follow"', page)
        self.assertNotIn("JobPosting", page)

    def test_private_archive_contains_only_private_notices(self):
        page = generate_job_pages.render_category_archive(self.jobs, "private")
        self.assertIn("<title>বেসরকারি চাকরির খবর", page)
        self.assertIn('href="https://chakrir-khobor.pages.dev/private-jobs"', page)
        self.assertIn("বেসরকারি পদ 0", page)
        self.assertNotIn(">সরকারি পদ 0</a>", page)

    def test_category_archive_refuses_thin_content(self):
        with self.assertRaises(ValueError):
            generate_job_pages.render_category_archive(self.jobs[:4], "government")

    def test_sitemap_includes_category_pages_and_only_indexable_job_details(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "jobs" / "visible-job").mkdir(parents=True)
            (root / "jobs" / "hidden-job").mkdir(parents=True)
            (root / "jobs" / "visible-job" / "index.html").write_text(
                '<meta name="robots" content="index,follow">', encoding="utf-8"
            )
            (root / "jobs" / "hidden-job" / "index.html").write_text(
                '<meta name="robots" content="noindex,follow">', encoding="utf-8"
            )
            for name in ("government-jobs.html", "private-jobs.html"):
                (root / name).write_text(
                    '<meta name="robots" content="index,follow">', encoding="utf-8"
                )
            (root / "jobs.json").write_text(
                '{"updated_at":"2026-12-23T00:00:00+00:00"}', encoding="utf-8"
            )
            sitemap_path = root / "sitemap.xml"
            sitemap_path.write_text(
                '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                '<url><loc>https://chakrir-khobor.pages.dev/</loc><lastmod>2026-12-22</lastmod></url>'
                '</urlset>', encoding="utf-8"
            )
            with patch.object(update_sitemap, "ROOT", root), \
                 patch.object(update_sitemap, "FEED_PATH", root / "jobs.json"), \
                 patch.object(update_sitemap, "SITEMAP_PATH", sitemap_path):
                self.assertTrue(update_sitemap.update_sitemap())
            result = sitemap_path.read_text(encoding="utf-8")
            self.assertIn("https://chakrir-khobor.pages.dev/government-jobs", result)
            self.assertIn("https://chakrir-khobor.pages.dev/private-jobs", result)
            self.assertIn("<lastmod>2026-12-23</lastmod>", result)
            self.assertIn("/jobs/visible-job/", result)
            self.assertIn("<loc>https://chakrir-khobor.pages.dev/jobs/visible-job/</loc><lastmod>2026-12-23</lastmod>", result)
            self.assertNotIn("/jobs/hidden-job/", result)


if __name__ == "__main__":
    unittest.main()
