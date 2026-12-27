import unittest

from scripts import generate_job_pages


class JobPageIndexabilityTests(unittest.TestCase):
    def test_sparse_internship_listing_is_not_indexed(self):
        job = {
            "requirements": (
                "Strong basics in your field and the drive to learn fast. "
                "Problem-solving and logical thinking. Good written and spoken "
                "communication in English and Bangla. Teamwork, ownership, and "
                "the habit of asking questions early."
            ),
            "benefits": "Competitive salary package. Partially subsidized lunch facility.",
            "how_to_apply": (
                "Applicant information. Experience and CV. Review and submit. "
                "Have your CV ready as a PDF, up to 10 MB."
            ),
        }
        self.assertFalse(generate_job_pages.has_substantive_details(job))

    def test_detailed_job_listing_remains_indexable(self):
        job = {
            "responsibilities": "Manage the daily work of the team and deliver operational targets. " * 8,
            "requirements": "A relevant degree and several years of applicable experience are required. " * 6,
            "benefits": "Health insurance and paid annual leave are provided.",
            "how_to_apply": "Submit the application through the employer's official careers portal.",
        }
        self.assertTrue(generate_job_pages.has_substantive_details(job))

    def test_verified_official_pdf_remains_indexable(self):
        job = {
            "official_notice_verified": True,
            "official_notice_text": "Verified official circular text. " * 20,
            "official_notice_pdf_url": (
                "https://alljobs.teletalk.com.bd/media/public/uploads/governments/jobs/circular.pdf"
            ),
        }
        self.assertTrue(generate_job_pages.has_substantive_details(job))

    def test_substantial_description_remains_indexable(self):
        job = {"description": "Specific responsibilities and role overview. " * 8}
        self.assertTrue(generate_job_pages.has_substantive_details(job))


import json


class JobPostingStructuredDataTests(unittest.TestCase):
    def verified_job(self):
        return {
            "id": "teletalk-15780",
            "job_code": "15780",
            "title": "অফিস সহায়ক",
            "organization": "পুলিশ সুপারের কার্যালয় মানিকগঞ্জ",
            "source_name": "Teletalk Alljobs",
            "source_url": "https://spmanikganj.teletalk.com.bd/",
            "published_at": "2026-12-17",
            "deadline": "2027-01-16",
            "location": "Manikganj",
            "official_notice_verified": True,
            "official_notice_text": "সরকারি নিয়োগ বিজ্ঞপ্তির পূর্ণ তথ্য। " * 30,
            "official_notice_pdf_url": "https://spmanikganj.teletalk.com.bd/docs/20261213.pdf",
        }

    def test_verified_complete_teletalk_notice_gets_jobposting_schema(self):
        job = self.verified_job()
        raw = generate_job_pages.build_job_posting_jsonld(job, "teletalk-15780")
        self.assertIsNotNone(raw)
        data = json.loads(raw)
        self.assertEqual(data["@type"], "JobPosting")
        self.assertEqual(data["title"], job["title"])
        self.assertEqual(data["datePosted"], "2026-12-17")
        self.assertEqual(data["validThrough"], "2027-01-16")
        self.assertEqual(data["hiringOrganization"]["name"], job["organization"])
        self.assertEqual(data["jobLocation"]["address"]["addressLocality"], "Manikganj")
        self.assertEqual(data["jobLocation"]["address"]["addressCountry"], "BD")
        self.assertIn("<p>", data["description"])
        self.assertEqual(data["identifier"]["value"], "15780")

    def test_incomplete_date_or_location_does_not_get_jobposting_schema(self):
        for field, value in (
            ("published_at", None),
            ("deadline", "not-a-date"),
            ("location", ""),
        ):
            job = self.verified_job()
            job[field] = value
            with self.subTest(field=field):
                self.assertIsNone(
                    generate_job_pages.build_job_posting_jsonld(job, "teletalk-15780")
                )

    def test_unverified_or_non_teletalk_apply_route_does_not_get_schema(self):
        job = self.verified_job()
        job["official_notice_verified"] = False
        self.assertIsNone(
            generate_job_pages.build_job_posting_jsonld(job, "teletalk-15780")
        )
        job = self.verified_job()
        job["source_name"] = "Unknown source"
        self.assertIsNone(
            generate_job_pages.build_job_posting_jsonld(job, "teletalk-15780")
        )

    def test_render_adds_jobposting_only_for_verified_complete_notice(self):
        job = self.verified_job()
        page = generate_job_pages.render(job, "teletalk-15780")
        self.assertIn('type="application/ld+json"', page)
        self.assertIn('"@type":"JobPosting"', page)
        job["published_at"] = None
        page = generate_job_pages.render(job, "teletalk-15780")
        self.assertNotIn('"@type":"JobPosting"', page)


if __name__ == "__main__":
    unittest.main()
