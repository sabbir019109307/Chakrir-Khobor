import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
