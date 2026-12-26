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


if __name__ == "__main__":
    unittest.main()
