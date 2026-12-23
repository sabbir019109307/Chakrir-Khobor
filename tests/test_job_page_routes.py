import unittest
from pathlib import Path
import json
import tempfile
import xml.etree.ElementTree as ET
from unittest.mock import patch

from scripts import update_sitemap as sitemap_updater

from scripts.generate_job_pages import slug_for


ROOT = Path(__file__).resolve().parents[1]


class JobPageRouteTests(unittest.TestCase):
    def test_generated_job_slugs_are_limited_to_140_characters(self):
        job = {"id": "job-" + ("x" * 200)}
        self.assertEqual(len(slug_for(job)), 140)

    def test_homepage_links_apply_the_same_slug_limit_as_the_generator(self):
        homepage = (ROOT / "index.html").read_text(encoding="utf-8")
        start = homepage.index("function jobDetailPath(job)")
        end = homepage.index("\n    }", start)
        job_detail_path = homepage[start:end]
        self.assertIn(".slice(0,140)", job_detail_path)
        self.assertIn("job.source_url", job_detail_path)

    def test_all_jobs_sitemap_lastmod_tracks_the_feed_date(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            feed_path = root / "jobs.json"
            sitemap_path = root / "sitemap.xml"
            feed_path.write_text(
                json.dumps({"updated_at": "2026-12-23T01:27:04+00:00"}),
                encoding="utf-8",
            )
            sitemap_path.write_text(
                """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://chakrir-khobor.pages.dev/</loc><lastmod>2026-12-22</lastmod><changefreq>daily</changefreq><priority>1.0</priority></url>
  <url><loc>https://chakrir-khobor.pages.dev/all-jobs</loc><changefreq>hourly</changefreq><priority>0.9</priority></url>
</urlset>
""",
                encoding="utf-8",
            )

            with patch.object(sitemap_updater, "ROOT", root), patch.object(
                sitemap_updater, "FEED_PATH", feed_path
            ), patch.object(sitemap_updater, "SITEMAP_PATH", sitemap_path):
                self.assertTrue(sitemap_updater.update_sitemap())

            tree = ET.parse(sitemap_path)
            entries = {
                item.find("{*}loc").text: item
                for item in tree.findall(".//{*}url")
            }
            archive = entries["https://chakrir-khobor.pages.dev/all-jobs"]
            self.assertEqual(archive.find("{*}lastmod").text, "2026-12-23")


if __name__ == "__main__":
    unittest.main()
