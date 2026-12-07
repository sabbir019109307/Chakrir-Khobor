import unittest
from datetime import date
from unittest.mock import patch

from scripts import collect_jobs


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class CollectorSafetyTests(unittest.TestCase):
    def test_teletalk_host_validation_rejects_lookalikes(self):
        self.assertTrue(collect_jobs.same_source("https://alljobs.teletalk.com.bd/"))
        self.assertTrue(collect_jobs.same_source("https://dcfeni.teletalk.com.bd/apply"))
        self.assertTrue(collect_jobs.same_source("http://teletalk.com.bd/"))
        self.assertFalse(collect_jobs.same_source("https://teletalk.com.bd.attacker.example/"))
        self.assertFalse(collect_jobs.same_source("https://notteletalk.com.bd/"))
        self.assertFalse(collect_jobs.same_source("https://user@alljobs.teletalk.com.bd/"))
        self.assertFalse(collect_jobs.same_source("https://alljobs.teletalk.com.bd:8443/"))

    def test_bcc_host_validation_is_exact(self):
        self.assertTrue(collect_jobs.same_bcc_source("https://erecruitment.bcc.gov.bd/exam/home"))
        self.assertTrue(collect_jobs.same_bcc_source("https://bcc.gov.bd/"))
        self.assertFalse(collect_jobs.same_bcc_source("https://bcc.gov.bd.attacker.example/"))
        self.assertFalse(collect_jobs.same_bcc_source("http://erecruitment.bcc.gov.bd/"))

    def test_bangla_date_and_invalid_date(self):
        self.assertEqual(collect_jobs.parse_date("প্রকাশ: ২০২৬-১২-০৭"), date(2026, 12, 7))
        self.assertIsNone(collect_jobs.parse_date("2026-19-45"))

    def test_division_is_inferred_from_explicit_official_host(self):
        self.assertEqual(
            collect_jobs.infer_division("https://dcfeni.teletalk.com.bd/"),
            "chattogram",
        )
        self.assertIsNone(collect_jobs.infer_division("জাতীয় পর্যায়ের নিয়োগ"))

    @patch("scripts.collect_jobs.requests.get")
    def test_api_rejects_expired_and_untrusted_application_links(self, mocked_get):
        mocked_get.return_value = FakeResponse({
            "govtJobs": [
                {
                    "job_primary_id": 123,
                    "job_title_bn": "অফিস সহায়ক",
                    "org_name_bn": "ফেনী জেলা",
                    "deadline_date": "2026-12-31",
                    "published_date": "2026-12-08",
                    "application_site_url": "http://dcfeni.teletalk.com.bd/apply",
                },
                {
                    "job_primary_id": 124,
                    "job_title_bn": "নিরাপত্তা প্রহরী",
                    "org_name_bn": "অজানা প্রতিষ্ঠান",
                    "deadline_date": "",
                    "application_site_url": "https://alljobs.teletalk.com.bd.attacker.example/apply",
                },
                {
                    "job_primary_id": 125,
                    "job_title_bn": "মেয়াদোত্তীর্ণ পদ",
                    "org_name_bn": "পরীক্ষা",
                    "deadline_date": "2026-12-06",
                    "application_site_url": "https://dcfeni.teletalk.com.bd/",
                },
            ]
        })

        found = {}
        collect_jobs.collect_api_jobs(found, date(2026, 12, 7))

        self.assertEqual(set(found), {"teletalk-123", "teletalk-124"})
        self.assertEqual(
            found["teletalk-123"]["source_url"],
            "https://dcfeni.teletalk.com.bd/apply",
        )
        self.assertEqual(
            found["teletalk-124"]["source_url"],
            "https://alljobs.teletalk.com.bd/",
        )
        self.assertEqual(found["teletalk-123"]["division"], "chattogram")
        self.assertIsNone(found["teletalk-123"]["published_at"])
        self.assertIsNone(found["teletalk-124"]["deadline"])
        mocked_get.assert_called_once()


if __name__ == "__main__":
    unittest.main()
