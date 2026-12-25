import unittest
from pathlib import Path
from datetime import date, datetime, timezone
from unittest.mock import patch

from scripts import collect_jobs


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
        self.status_code = 200

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload

    @property
    def text(self):
        return self.payload

    @property
    def content(self):
        return self.payload.encode("utf-8")


class CollectorSafetyTests(unittest.TestCase):
    def test_published_feed_limit_includes_more_than_150_jobs(self):
        source = (Path(__file__).resolve().parents[1] / "scripts" / "collect_jobs.py").read_text(encoding="utf-8")
        self.assertIn('published_jobs = jobs[:300]', source)
        self.assertIn('"count": len(published_jobs)', source)
        self.assertIn('"jobs": published_jobs', source)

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

    def test_bpsc_exam_register_is_included_as_official_update_source(self):
        self.assertEqual(
            collect_jobs.BPSC_PAGES["psc-exams"],
            "https://bpsc.gov.bd/pages/psc-exams",
        )

    def test_bpsc_title_cleanup_preserves_bengali_ordinal_numbers(self):
        self.assertEqual(
            collect_jobs.clean_bpsc_title("৫০তম বিসিএস পরীক্ষা-২০২৫ এর অধীন নন-ক্যাডার"),
            "৫০তম বিসিএস পরীক্ষা-২০২৫ এর অধীন নন-ক্যাডার",
        )
        self.assertEqual(
            collect_jobs.clean_bpsc_title("১২. নিয়োগ পরীক্ষার সময়সূচি"),
            "নিয়োগ পরীক্ষার সময়সূচি",
        )

    def test_bangla_date_and_invalid_date(self):
        self.assertEqual(collect_jobs.parse_date("প্রকাশ: ২০২৬-১২-০৭"), date(2026, 12, 7))
        self.assertIsNone(collect_jobs.parse_date("2026-19-45"))

    def test_collection_date_uses_bangladesh_calendar_not_utc_date(self):
        before_bangladesh_midnight = datetime(2026, 12, 18, 17, 59, tzinfo=timezone.utc)
        at_bangladesh_midnight = datetime(2026, 12, 18, 18, 0, tzinfo=timezone.utc)
        later_that_evening = datetime(2026, 12, 18, 21, 54, tzinfo=timezone.utc)

        self.assertEqual(collect_jobs.bangladesh_today(before_bangladesh_midnight), date(2026, 12, 18))
        self.assertEqual(collect_jobs.bangladesh_today(at_bangladesh_midnight), date(2026, 12, 19))
        self.assertEqual(collect_jobs.bangladesh_today(later_that_evening), date(2026, 12, 19))

    def test_district_inference_supports_bangla_and_english_without_guessing_division_only(self):
        self.assertEqual(
            collect_jobs.infer_districts("Postal Operator (Mymensingh HO)"),
            ["mymensingh"],
        )
        self.assertEqual(
            collect_jobs.infer_districts("ময়মনসিংহ প্রধান ডাকঘর"),
            ["mymensingh"],
        )
        self.assertEqual(
            collect_jobs.infer_districts("Mymensingh and Netrokona Districts"),
            ["mymensingh", "netrokona"],
        )
        self.assertEqual(
            collect_jobs.infer_districts("Postal Operator (Mymensingh Dvn)"),
            [],
        )
        self.assertEqual(
            collect_jobs.infer_districts("সিকিউরিটি গার্ড (ময়মনসিংহ বিভাগ)"),
            [],
        )
        self.assertEqual(
            collect_jobs.infer_districts("পোস্টম্যান (জামালপুর বিভাগ)"),
            [],
        )

        self.assertEqual(
            collect_jobs.infer_districts("Anywhere in Bangladesh"),
            [],
        )

    def test_explicit_district_location_infers_division_without_guessing(self):
        self.assertEqual(
            collect_jobs.infer_districts("Ashashuni, Sathkhira"),
            ["satkhira"],
        )
        self.assertEqual(
            collect_jobs.infer_division_from_districts(["satkhira"]),
            "khulna",
        )
        self.assertEqual(
            collect_jobs.infer_division_from_districts(["satkhira", "khulna"]),
            "khulna",
        )
        self.assertIsNone(
            collect_jobs.infer_division_from_districts(["satkhira", "dhaka"])
        )
        self.assertIsNone(collect_jobs.infer_division_from_districts([]))

    @patch("scripts.collect_jobs.requests.get")
    def test_api_searches_beyond_default_page_for_mymensingh_and_neighbouring_districts(self, mocked_get):
        default_payload = {"govtJobs": []}
        mymensingh_payload = {
            "govtJobs": [{
                "job_primary_id": 15441,
                "job_title_bn": "ডাক অপারেটর",
                "job_title_en": "Postal Operator (Mymensingh HO)",
                "org_name_bn": "Office of the Postmaster General, Central Circle (PMGCC)",
                "deadline_date": "2026-12-30",
                "application_site_url": "https://pmgcc.teletalk.com.bd/",
                "vacancy": 12,
            }]
        }
        jamalpur_payload = {
            "govtJobs": [{
                "job_primary_id": 15457,
                "job_title_bn": "পোস্টম্যান",
                "job_title_en": "Postman (Jamalpur Dvn)",
                "org_name_bn": "Office of the Postmaster General, Central Circle (PMGCC)",
                "deadline_date": "2026-12-30",
                "application_site_url": "https://pmgcc.teletalk.com.bd/",
                "vacancy": 9,
            }]
        }
        def fake_get(url, params, **kwargs):
            keyword = params.get("searchKeyword", "")
            payloads = {
                "": default_payload,
                "Mymensingh": mymensingh_payload,
                "Jamalpur": jamalpur_payload,
            }
            return FakeResponse(payloads.get(keyword, {"govtJobs": []}))

        mocked_get.side_effect = fake_get
        found = {}
        collect_jobs.collect_api_jobs(found, date(2026, 12, 8))

        mymensingh_job = found["teletalk-15441"]
        self.assertEqual(mymensingh_job["district"], "mymensingh")
        self.assertEqual(mymensingh_job["districts"], ["mymensingh"])
        self.assertEqual(mymensingh_job["division"], "mymensingh")
        self.assertEqual(mymensingh_job["location"], "Mymensingh")

        jamalpur_job = found["teletalk-15457"]
        self.assertEqual(jamalpur_job["division"], "mymensingh")
        self.assertIsNone(jamalpur_job["district"])
        self.assertEqual(jamalpur_job["districts"], [])
        self.assertEqual(
            {call.kwargs["params"]["searchKeyword"] for call in mocked_get.call_args_list},
            set([""] + list(collect_jobs.LOCATION_SEARCH_TERMS)),
        )
        self.assertTrue(all(call.kwargs["timeout"] == 12 for call in mocked_get.call_args_list))
        for district in ("Khulna", "Barishal", "Sylhet", "Rangpur", "Chattogram", "Rajshahi"):
            self.assertIn(district, collect_jobs.LOCATION_SEARCH_TERMS)

    @patch("scripts.collect_jobs.requests.get")
    def test_dme_2026_jobs_use_gazipur_from_official_circular_scope(self, mocked_get):
        mocked_get.return_value = FakeResponse({
            "govtJobs": [{
                "job_primary_id": 15672,
                "job_title_bn": "প্রশাসনিক কর্মকর্তা",
                "org_name_bn": "মাদ্রাসা শিক্ষা অধিদপ্তর",
                "deadline_date": "2026-12-31",
                "application_site_url": "https://dme.teletalk.com.bd/dme_2026/",
            }]
        })
        found = {}
        collect_jobs.collect_api_jobs(found, date(2026, 12, 12))
        job = found["teletalk-15672"]
        self.assertEqual(job["district"], "gazipur")
        self.assertEqual(job["districts"], ["gazipur"])
        self.assertEqual(job["division"], "dhaka")
        self.assertIn("বিএমটিটিআই", job["location"])
        self.assertIn("গাজীপুর", job["location"])

    def test_division_is_inferred_from_explicit_official_host(self):
        self.assertEqual(
            collect_jobs.infer_division("https://dcfeni.teletalk.com.bd/"),
            "chattogram",
        )
        self.assertIsNone(collect_jobs.infer_division("জাতীয় পর্যায়ের নিয়োগ"))

    def test_multi_city_location_uses_the_first_named_city(self):
        self.assertEqual(
            collect_jobs.infer_division("Chattogram, Dhaka"),
            "chattogram",
        )
        self.assertEqual(
            collect_jobs.infer_division("Dhaka, Chattogram"),
            "dhaka",
        )
        self.assertIsNone(
            collect_jobs.infer_division("Anywhere in Bangladesh")
        )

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
        self.assertEqual(
            mocked_get.call_count, 1 + len(collect_jobs.LOCATION_SEARCH_TERMS)
        )
        self.assertEqual(
            {"searchKeyword": "Mymensingh"},
            next(call.kwargs["params"] for call in mocked_get.call_args_list
                 if call.kwargs["params"]["searchKeyword"] == "Mymensingh"),
        )

    @patch("scripts.collect_jobs.requests.get")
    def test_api_keeps_district_results_when_default_search_fails(self, mocked_get):
        def fake_get(url, params, **kwargs):
            keyword = params["searchKeyword"]
            if keyword == "":
                raise collect_jobs.requests.exceptions.HTTPError("502 default search")
            if keyword == "Mymensingh":
                return FakeResponse({
                    "govtJobs": [{
                        "job_primary_id": 678,
                        "job_title_bn": "অফিস সহায়ক",
                        "org_name_bn": "ময়মনসিংহ জেলা",
                        "deadline_date": "2026-12-31",
                        "published_date": "2026-12-18",
                        "application_site_url": "https://dcmyme.teletalk.com.bd/apply",
                    }]
                })
            return FakeResponse({"govtJobs": []})

        mocked_get.side_effect = fake_get
        found = {}
        count = collect_jobs.collect_api_jobs(found, date(2026, 12, 20))

        self.assertEqual(count, 1)
        self.assertIn("teletalk-678", found)
        diagnostics = collect_jobs.DEBUG_INFO["teletalk_api"]
        self.assertGreater(diagnostics["successful_searches"], 0)
        self.assertTrue(any("default search" in error for error in diagnostics["query_errors"]))

    @patch("scripts.collect_jobs.requests.get")
    def test_api_stops_repeating_district_queries_when_endpoint_is_down(self, mocked_get):
        def unavailable(*args, **kwargs):
            response = collect_jobs.requests.Response()
            response.status_code = 502
            raise collect_jobs.requests.HTTPError("502 Bad Gateway", response=response)

        mocked_get.side_effect = unavailable
        with self.assertRaises(collect_jobs.requests.RequestException):
            collect_jobs.collect_api_jobs({}, date(2026, 12, 20))

        self.assertEqual(mocked_get.call_count, 2)
        diagnostics = collect_jobs.DEBUG_INFO["teletalk_api"]
        self.assertEqual(diagnostics["successful_searches"], 0)
        self.assertEqual(
            diagnostics["skipped_search_terms"],
            len(collect_jobs.LOCATION_SEARCH_TERMS) - 1,
        )
        self.assertEqual(len(diagnostics["query_errors"]), 2)

    @patch("scripts.collect_jobs.requests.get")
    def test_api_omits_implausibly_old_published_dates_but_keeps_valid_dates(self, mocked_get):
        mocked_get.return_value = FakeResponse({
            "govtJobs": [
                {
                    "job_primary_id": 15453,
                    "job_title_bn": "অফিস সহকারী কাম কম্পিউটার মুদ্রাক্ষরিক",
                    "org_name_bn": "বাংলাদেশ ডাক বিভাগ",
                    "published_date": "2001-01-30",
                    "deadline_date": "2026-12-30",
                    "application_site_url": "https://pmgcc.teletalk.com.bd/",
                },
                {
                    "job_primary_id": 15780,
                    "job_title_bn": "অফিস সহায়ক",
                    "org_name_bn": "পুলিশ সুপারের কার্যালয়",
                    "published_date": "2026-12-17",
                    "deadline_date": "2027-01-16",
                    "application_site_url": "https://alljobs.teletalk.com.bd/",
                },
            ]
        })
        found = {}
        collect_jobs.collect_api_jobs(found, date(2026, 12, 19))

        self.assertIsNone(found["teletalk-15453"]["published_at"])
        self.assertEqual(found["teletalk-15453"]["deadline"], "2026-12-30")
        self.assertEqual(found["teletalk-15780"]["published_at"], "2026-12-17")

    @patch("scripts.collect_jobs.requests.get")
    def test_api_preserves_location_and_prefers_it_over_employer_name(self, mocked_get):
        mocked_get.return_value = FakeResponse({
            "govtJobs": [
                {
                    "job_primary_id": 126,
                    "job_title_bn": "অফিস সহকারী",
                    "org_name_bn": "ঢাকা জেলা কার্যালয়",
                    "district": "Jamalpur",
                    "location": "Jamalpur",
                    "deadline_date": "2026-12-31",
                    "published_date": "2026-12-07",
                    "application_site_url": "https://alljobs.teletalk.com.bd/",
                }
            ]
        })
        found = {}
        collect_jobs.collect_api_jobs(found, date(2026, 12, 8))
        job = found["teletalk-126"]
        self.assertEqual(job["location"], "Jamalpur")
        self.assertEqual(job["division"], "mymensingh")


    def test_postmaster_general_mymensingh_head_office_job_is_district_tagged(self):
        found = {}
        # This mirrors the same location/title fields returned by the Teletalk job search API.
        job = {
            "job_primary_id": 15441,
            "job_title_bn": "ডাক অপারেটর",
            "job_title_en": "Postal Operator (Mymensingh HO)",
            "org_name_bn": "Office of the Postmaster General, Central Circle (PMGCC)",
            "deadline_date": "2026-12-30",
            "application_site_url": "https://pmgcc.teletalk.com.bd/",
        }
        self.assertEqual(
            collect_jobs.infer_districts(
                " ".join([job["job_title_en"], job["org_name_bn"]])
            ),
            ["mymensingh"],
        )
        self.assertEqual(
            collect_jobs.infer_division(
                " ".join([job["job_title_en"], job["org_name_bn"]])
            ),
            "mymensingh",
        )

    def test_mymensingh_division_post_is_not_mislabeled_as_mymensingh_district(self):
        self.assertEqual(
            collect_jobs.infer_districts("Runner (Mymensingh Dvn)"),
            [],
        )
        self.assertEqual(
            collect_jobs.infer_division("Runner (Mymensingh Dvn)"),
            "mymensingh",
        )

    def test_brac_head_office_is_mapped_to_verified_dhaka_headquarters(self):
        self.assertEqual(
            collect_jobs.normalize_brac_location("Head Office"),
            "Head Office, Dhaka",
        )
        self.assertEqual(
            collect_jobs.normalize_brac_location("BRAC Head Office"),
            "Head Office, Dhaka",
        )
        self.assertEqual(
            collect_jobs.normalize_brac_location("Anywhere in Bangladesh"),
            "Anywhere in Bangladesh",
        )
        self.assertIsNone(collect_jobs.infer_division(
            collect_jobs.normalize_brac_location("Anywhere in Bangladesh")
        ))

    @patch("scripts.collect_jobs.requests.get")
    def test_acc_jobs_with_no_posting_location_are_not_assigned_to_dhaka(self, mocked_get):
        mocked_get.return_value = FakeResponse({
            "govtJobs": [{
                "job_primary_id": 777,
                "job_title_bn": "ডাটা এন্ট্রি/কন্ট্রোল অপারেটর",
                "org_name_bn": "Anti-Corruption Commission(ACC)",
                "deadline_date": "2026-12-31",
                "application_site_url": "https://acc.teletalk.com.bd/acc_2026/",
            }]
        })
        found = {}
        collect_jobs.collect_api_jobs(found, date(2026, 12, 8))
        job = found["teletalk-777"]
        self.assertIsNone(job["division"])
        self.assertEqual(job["location"], "কর্মস্থল বিজ্ঞপ্তিতে নির্দিষ্ট নয়")

    def test_brac_collector_uses_searchable_official_listing(self):
        self.assertEqual(
            collect_jobs.BRAC_JOBS_URL,
            "https://careers.brac.net/jobs?job_search=Brac",
        )

    def test_brac_source_validation_is_exact(self):
        self.assertTrue(collect_jobs.same_brac_source(
            "https://careers.brac.net/jobs/sample-role-123"
        ))
        self.assertFalse(collect_jobs.same_brac_source(
            "https://careers.brac.net.attacker.example/jobs/sample-role"
        ))
        self.assertFalse(collect_jobs.same_brac_source(
            "http://careers.brac.net/jobs/sample-role"
        ))
        self.assertFalse(collect_jobs.same_brac_source(
            "https://careers.brac.net/"
        ))

    def test_teletalk_query_errors_trigger_previous_job_preservation(self):
        self.assertTrue(collect_jobs.teletalk_has_query_errors({
            "teletalk_api": {"query_errors": ["(default search): HTTPError: 502"]}
        }))
        self.assertFalse(collect_jobs.teletalk_has_query_errors({
            "teletalk_api": {"query_errors": []}
        }))
        self.assertFalse(collect_jobs.teletalk_has_query_errors({}))

    def test_all_source_outage_fallback_does_not_restore_expired_jobs(self):
        previous = [
            {"id": "still-open", "deadline": "2026-12-31"},
            {"id": "expired", "deadline": "2026-12-18"},
            {"deadline": "2026-12-31"},
        ]
        restored = collect_jobs.current_previous_jobs(previous, date(2026, 12, 19))
        self.assertEqual(set(restored), {"still-open"})

    def test_preserves_previous_private_jobs_until_deadline(self):
        active = {
            "id": "pulsetech-active",
            "category": "private",
            "deadline": "2026-12-31",
            "source_name": "PulseTech Careers (official)",
        }
        expired = {
            "id": "pulsetech-expired",
            "category": "private",
            "deadline": "2026-12-01",
            "source_name": "PulseTech Careers (official)",
        }
        found = {}
        count = collect_jobs.preserve_unseen_active_private_jobs(
            found, [active, expired], date(2026, 12, 8)
        )
        self.assertEqual(count, 1)
        self.assertEqual(set(found), {"pulsetech-active"})

    def test_preserves_active_teletalk_government_jobs_during_feed_outage(self):
        active = {
            "id": "teletalk-active",
            "category": "government",
            "deadline": "2026-12-31",
            "source_name": "Teletalk Alljobs",
            "source_url": "https://acc.teletalk.com.bd/acc_2026/",
        }
        expired = {
            "id": "teletalk-expired",
            "category": "government",
            "deadline": "2026-12-19",
            "source_name": "Teletalk Alljobs",
            "source_url": "https://acc.teletalk.com.bd/acc_2026/",
        }
        old_undated = {
            "id": "teletalk-old-undated",
            "category": "government",
            "collected_at": "2026-12-01T00:00:00+00:00",
            "source_name": "Teletalk Alljobs",
            "source_url": "https://acc.teletalk.com.bd/acc_2026/",
        }
        untrusted = {
            "id": "teletalk-untrusted",
            "category": "government",
            "deadline": "2026-12-31",
            "source_name": "Teletalk Alljobs",
            "source_url": "https://teletalk.com.bd.attacker.example/apply",
        }
        private = {
            "id": "private-job",
            "category": "private",
            "deadline": "2026-12-31",
            "source_name": "Teletalk Alljobs",
            "source_url": "https://acc.teletalk.com.bd/acc_2026/",
        }
        found = {"already-current": {"id": "already-current"}}

        count = collect_jobs.preserve_unseen_active_teletalk_jobs(
            found,
            [active, expired, old_undated, untrusted, private],
            date(2026, 12, 20),
        )

        self.assertEqual(count, 1)
        self.assertEqual(set(found), {"already-current", "teletalk-active"})

    def test_preserves_undated_private_jobs_only_for_limited_time(self):
        recent = {
            "id": "recent-undated",
            "category": "private",
            "collected_at": "2026-12-01T00:00:00+00:00",
        }
        old = {
            "id": "old-undated",
            "category": "private",
            "collected_at": "2026-10-01T00:00:00+00:00",
        }
        found = {}
        collect_jobs.preserve_unseen_active_private_jobs(
            found, [recent, old], date(2026, 12, 8)
        )
        self.assertEqual(set(found), {"recent-undated"})

    def test_english_date_parser(self):
        self.assertEqual(
            collect_jobs.parse_english_date("Dec 15, 2026"),
            date(2026, 12, 15),
        )
        self.assertEqual(
            collect_jobs.parse_english_date("December 15, 2026"),
            date(2026, 12, 15),
        )

    def test_rsc_deadline_parser_and_job_table_ignore_navigation(self):
        self.assertEqual(
            collect_jobs.parse_rsc_deadline("10 December 2026"),
            date(2026, 12, 10),
        )
        html = """
        <html><body>
          <nav><a href="/about-us/">About Us</a><a href="/governance/">Governance</a></nav>
          <table>
            <tr><th>Job Title</th><th>Location</th><th>Deadline</th></tr>
            <tr><td><a href="/career/osh-specialist/">OSH Training Program Specialist</a></td>
                <td>Anywhere in Bangladesh</td><td>10 December 2026</td></tr>
            <tr><td>Past role</td><td>Dhaka</td><td>01 December 2026</td></tr>
          </table>
        </body></html>
        """
        soup = collect_jobs.BeautifulSoup(html, "html.parser")
        jobs = collect_jobs.parse_rsc_career_table(soup, date(2026, 12, 8))
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["title"], "OSH Training Program Specialist")
        self.assertEqual(jobs[0]["source_url"], "https://rsc-bd.org/career/osh-specialist/")

    def test_rsc_text_block_listing_ignores_navigation_and_stops_after_vacancies(self):
        html = """
        <html><body>
          <nav><a href="/about-us/">About Us</a><a href="/governance/">Governance</a></nav>
          <section>
            <h2>Job Title</h2><h2>Location</h2><h2>Deadline</h2>
            <h3>OSH Training Program Specialist</h3>
            <p>Anywhere in Bangladesh</p><p>10 December 2026</p>
            <h3>Senior Officer - HR</h3>
            <p>Anywhere in Bangladesh</p><p>10 December 2026</p>
            <h3>Junior Engineer - Electrical Safety</h3>
            <p>Chattogram, Dhaka</p><p>25 December 2026</p>
          </section>
          <section><h2>Life at RSC</h2><p>Make Safety Happen</p></section>
        </body></html>
        """
        soup = collect_jobs.BeautifulSoup(html, "html.parser")
        jobs = collect_jobs.parse_rsc_career_table(soup, date(2026, 12, 8))
        self.assertEqual(len(jobs), 3)
        self.assertEqual(
            [job["title"] for job in jobs],
            ["OSH Training Program Specialist", "Senior Officer - HR", "Junior Engineer - Electrical Safety"],
        )
        self.assertEqual(jobs[2]["division"], "chattogram")
        self.assertTrue(all(job["source_url"] == collect_jobs.RSC_CAREERS_URL for job in jobs))

    @patch("scripts.collect_jobs.requests.get")
    def test_brac_collector_retries_keyword_listing_when_first_response_is_empty(self, mocked_get):
        mocked_get.side_effect = [
            FakeResponse("<html><body></body></html>"),
            FakeResponse("""
            <html><body><table>
              <tr><th>Job Title</th><th>Location</th><th>Deadline</th></tr>
              <tr><td><a href="/jobs/field-officer-999">Field Officer</a></td>
                  <td>Mymensingh</td><td>Dec 18, 2026</td></tr>
            </table></body></html>
            """),
        ]
        found = {}
        count = collect_jobs.collect_brac_jobs(found, date(2026, 12, 8))
        self.assertEqual(count, 1)
        self.assertIn("brac-field-officer-999", found)
        self.assertEqual(mocked_get.call_count, 2)

    @patch("scripts.collect_jobs.requests.get")
    def test_brac_collector_adds_private_job_and_skips_expired(self, mocked_get):
        mocked_get.return_value = FakeResponse("""
        <html><body><table>
          <tr><th>Job Title</th><th>Location</th><th>Deadline</th></tr>
          <tr><td><a href="/jobs/data-manager-123">Data Manager</a></td>
              <td>Mymensingh</td><td>Dec 15, 2026</td></tr>
          <tr><td><a href="/jobs/expired-role-122">Expired Role</a></td>
              <td>Dhaka</td><td>Dec 01, 2026</td></tr>
        </table></body></html>
        """)
        found = {}
        count = collect_jobs.collect_brac_jobs(found, date(2026, 12, 8))
        self.assertEqual(count, 1)
        self.assertEqual(set(found), {"brac-data-manager-123"})
        job = found["brac-data-manager-123"]
        self.assertEqual(job["category"], "private")
        self.assertEqual(job["organization"], "BRAC")
        self.assertEqual(job["division"], "mymensingh")
        self.assertEqual(job["deadline"], "2026-12-15")
        self.assertEqual(
            job["source_url"],
            "https://careers.brac.net/jobs/data-manager-123",
        )


    def test_employer_job_url_allowlist_is_exact(self):
        self.assertTrue(collect_jobs.same_employer_job_url(
            "https://www.pulsetechltd.com/careers/26-nov-26/executive-finance/",
            "www.pulsetechltd.com", "/careers/"
        ))
        self.assertFalse(collect_jobs.same_employer_job_url(
            "https://www.pulsetechltd.com.attacker.example/careers/job/",
            "www.pulsetechltd.com", "/careers/"
        ))
        self.assertFalse(collect_jobs.same_employer_job_url(
            "http://rsc-bd.org/career/job/",
            "rsc-bd.org", "/"
        ))

    def test_pulsetech_apex_and_www_hosts_are_allowed_but_lookalikes_are_not(self):
        self.assertTrue(collect_jobs.same_employer_job_url(
            "https://pulsetechltd.com/careers/role/", "pulsetechltd.com", "/careers/"
        ))
        self.assertTrue(collect_jobs.same_employer_job_url(
            "https://www.pulsetechltd.com/careers/role/", "www.pulsetechltd.com", "/careers/"
        ))
        self.assertFalse(collect_jobs.same_employer_job_url(
            "https://pulsetechltd.com.attacker.example/careers/role/",
            "pulsetechltd.com", "/careers/"
        ))

    @patch("scripts.collect_jobs.requests.get")
    def test_pulsetech_collector_adds_private_job_and_skips_expired(self, mocked_get):
        mocked_get.return_value = FakeResponse("""
        <html><body>
          <article>
            <a href="/careers/26-nov-26/executive-finance-accounts/">
              Executive - Finance &amp; Accounts
            </a>
            <a href="/careers/26-nov-26/executive-finance-accounts/apply/">Apply now</a>
            <p>Head Office, Dhaka Full-time 2 openings 24 days left 31 Dec 2026</p>
          </article>
          <article>
            <a href="/careers/01-nov-26/expired-role/">Expired Role</a>
            <p>Dhaka Closes at the end of 01 Dec 2026</p>
          </article>
        </body></html>
        """)
        found = {}
        count = collect_jobs.collect_pulsetech_jobs(found, date(2026, 12, 8))
        self.assertEqual(count, 1)
        self.assertEqual(set(found), {"pulsetech-executive-finance-accounts"})
        job = found["pulsetech-executive-finance-accounts"]
        self.assertEqual(job["category"], "private")
        self.assertEqual(job["organization"], "PulseTech")
        self.assertEqual(job["division"], "dhaka")
        self.assertEqual(job["deadline"], "2026-12-31")

    @patch("scripts.collect_jobs.requests.get")
    def test_pulsetech_collector_falls_back_to_www_when_apex_dns_fails(self, mocked_get):
        mocked_get.side_effect = [
            collect_jobs.requests.exceptions.ConnectionError("temporary DNS failure"),
            FakeResponse("""
            <html><body>
              <article>
                <a href="/careers/26-nov-26/executive-finance-accounts/">
                  Executive - Finance &amp; Accounts
                </a>
                <p>Head Office, Dhaka Full-time 2 openings 31 Dec 2026</p>
              </article>
            </body></html>
            """),
        ]
        found = {}
        count = collect_jobs.collect_pulsetech_jobs(found, date(2026, 12, 8))
        self.assertEqual(count, 1)
        self.assertEqual(mocked_get.call_count, 2)
        self.assertEqual(
            mocked_get.call_args_list[1].args[0],
            "https://www.pulsetechltd.com/careers/",
        )
        job = found["pulsetech-executive-finance-accounts"]
        self.assertEqual(
            job["source_url"],
            "https://www.pulsetechltd.com/careers/26-nov-26/executive-finance-accounts/",
        )

    @patch("scripts.collect_jobs.requests.get")
    def test_rsc_collector_parses_deadline_and_location(self, mocked_get):
        mocked_get.return_value = FakeResponse("""
        <html><body>
          <nav><a href="/about-us/">About Us</a><a href="/governance/">Governance</a></nav>
          <table>
            <tr><th>Job Title</th><th>Location</th><th>Deadline</th></tr>
            <tr><td><a href="/career/osh-specialist/">OSH Training Program Specialist</a></td>
                <td>Anywhere in Bangladesh</td><td>10 December 2026</td></tr>
          </table>
        </body></html>
        """)
        found = {}
        count = collect_jobs.collect_rsc_jobs(found, date(2026, 12, 8))
        self.assertEqual(count, 1)
        job = found["rsc-osh-specialist"]
        self.assertEqual(job["category"], "private")
        self.assertEqual(job["deadline"], "2026-12-10")
        self.assertIsNone(job["division"])


    @patch("scripts.collect_jobs.render_official_page")
    @patch("scripts.collect_jobs.requests.get")
    def test_brac_collector_uses_browser_fallback_for_javascript_listing(self, mocked_get, mocked_render):
        mocked_get.return_value = FakeResponse("<html><body><div id='__next'></div></body></html>")
        mocked_render.return_value = ("""
        <html><body><table>
          <tr><td><a href="/jobs/field-officer-999">Field Officer</a></td>
              <td>Mymensingh</td><td>Dec 18, 2026</td></tr>
        </table></body></html>
        """, "https://careers.brac.net/jobs?job_search=Brac")
        found = {}
        count = collect_jobs.collect_brac_jobs(found, date(2026, 12, 8))
        self.assertEqual(count, 1)
        job = found["brac-field-officer-999"]
        self.assertEqual(job["category"], "private")
        self.assertEqual(job["division"], "mymensingh")
        self.assertEqual(job["deadline"], "2026-12-18")
        mocked_render.assert_called_once_with(
            collect_jobs.BRAC_JOBS_URL,
            {collect_jobs.BRAC_HOST},
            load_more_text="Load more",
        )

    @patch("scripts.collect_jobs.render_official_page")
    @patch("scripts.collect_jobs.requests.get")
    def test_rsc_collector_uses_browser_fallback_without_disabling_tls(self, mocked_get, mocked_render):
        mocked_get.side_effect = collect_jobs.requests.exceptions.SSLError("certificate validation failed")
        mocked_render.return_value = ("""
        <html><body><table>
          <tr><th>Job Title</th><th>Location</th><th>Deadline</th></tr>
          <tr><td><a href="/career/osh-specialist/">OSH Training Program Specialist</a></td>
              <td>Anywhere in Bangladesh</td><td>10 December 2026</td></tr>
        </table></body></html>
        """, "https://rsc-bd.org/career/")
        found = {}
        count = collect_jobs.collect_rsc_jobs(found, date(2026, 12, 8))
        self.assertEqual(count, 1)
        job = found["rsc-osh-specialist"]
        self.assertEqual(job["category"], "private")
        self.assertEqual(job["deadline"], "2026-12-10")
        self.assertEqual(job["source_url"], "https://rsc-bd.org/career/osh-specialist/")
        mocked_render.assert_called_once()


    def test_official_career_fetch_retries_transient_network_errors(self):
        self.assertEqual(
            collect_jobs.RETRY_STATUS_CODES,
            (429, 500, 502, 503, 504),
        )
        self.assertEqual(collect_jobs.HTTP_RETRY.total, 3)
        self.assertEqual(collect_jobs.HTTP_RETRY.connect, 3)
        self.assertEqual(collect_jobs.HTTP_RETRY.read, 2)

    def test_fakir_group_source_validation_is_exact(self):
        self.assertTrue(collect_jobs.same_fakir_job_url(
            "https://career.fakirgroup.com/job_description.php?id='154'"
        ))
        self.assertTrue(collect_jobs.same_fakir_job_url(
            "https://career.fakirgroup.com/job_description.php?id=154"
        ))
        self.assertFalse(collect_jobs.same_fakir_job_url(
            "https://career.fakirgroup.com.attacker.example/job_description.php?id=154"
        ))
        self.assertFalse(collect_jobs.same_fakir_job_url(
            "http://career.fakirgroup.com/job_description.php?id=154"
        ))
        self.assertFalse(collect_jobs.same_fakir_job_url(
            "https://career.fakirgroup.com/job_description.php?id=abc"
        ))
        self.assertFalse(collect_jobs.same_fakir_job_url(
            "https://career.fakirgroup.com/careers/?id=154"
        ))

    def test_fakir_date_parser_handles_numeric_and_text_months(self):
        self.assertEqual(
            collect_jobs.parse_fakir_date("12-12-2026"),
            date(2026, 12, 12),
        )
        self.assertEqual(
            collect_jobs.parse_fakir_date("12-Dec-2026"),
            date(2026, 12, 12),
        )
        self.assertIsNone(collect_jobs.parse_fakir_date("32-13-2026"))

    def test_fakir_listing_parses_open_jobs_and_skips_expired_or_untrusted_links(self):
        html = """
        <html><body>
          <article>
            <a href="/job_description.php?id='154'">Officer/Jr. Officer - CCTV Monitoring Cell</a>
            <span>Negotiable</span><span>Last Date :12-12-2026</span>
            <span>Fakir Knitwears Ltd.</span>
            <a href="/job_description.php?id='154'">Job Details</a>
          </article>
          <article>
            <a href="/job_description.php?id='155'">Junior Officer - Knitting</a>
            <span>Last Date :15-12-2026</span><span>Fakir Knitwears Ltd.</span>
          </article>
          <article>
            <a href="/job_description.php?id='120'">Expired role</a>
            <span>Last Date :01-12-2026</span><span>Fakir Knitwears Ltd.</span>
          </article>
          <article>
            <a href="https://career.fakirgroup.com.attacker.example/job_description.php?id=156">Fake job</a>
            <span>Last Date :15-12-2026</span><span>Fakir Knitwears Ltd.</span>
          </article>
        </body></html>
        """
        soup = collect_jobs.BeautifulSoup(html, "html.parser")
        jobs = collect_jobs.parse_fakir_listing(soup, date(2026, 12, 8))
        self.assertEqual([job["id"] for job in jobs], ["fakir-154", "fakir-155"])
        self.assertEqual(jobs[0]["deadline"], "2026-12-12")
        self.assertEqual(jobs[0]["source_name"], "Fakir Group Careers (official)")

    @patch("scripts.collect_jobs.HTTP_SESSION.get")
    def test_fakir_collector_enriches_active_job_with_official_location(self, mocked_get):
        listing = """
        <html><body><article>
          <a href="/job_description.php?id='154'">Officer/Jr. Officer - CCTV Monitoring Cell</a>
          <span>Last Date :12-12-2026</span><span>Fakir Knitwears Ltd.</span>
        </article></body></html>
        """
        detail = """
        <html><body>
          <p>Date Posted</p><p>03-Dec-2026</p>
          <p>Location</p><p>Kayempur, Fatullah, Narayanganj-1420.</p>
        </body></html>
        """
        mocked_get.side_effect = [FakeResponse(listing), FakeResponse(detail)]
        found = {}
        count = collect_jobs.collect_fakirgroup_jobs(found, date(2026, 12, 8))
        self.assertEqual(count, 1)
        job = found["fakir-154"]
        self.assertEqual(job["published_at"], "2026-12-03")
        self.assertEqual(job["deadline"], "2026-12-12")
        self.assertEqual(job["location"], "Kayempur, Fatullah, Narayanganj-1420.")
        self.assertEqual(job["division"], "dhaka")
        self.assertEqual(mocked_get.call_count, 2)


    def test_anf_job_url_validation_is_exact(self):
        self.assertTrue(collect_jobs.same_anf_job_url(
            "https://anfintbd.com/careers/?anf_job=8636"
        ))
        self.assertTrue(collect_jobs.same_anf_job_url(
            "https://www.anfintbd.com/careers/?anf_job=8636"
        ))
        self.assertFalse(collect_jobs.same_anf_job_url(
            "https://anfintbd.com.attacker.example/careers/?anf_job=8636"
        ))
        self.assertFalse(collect_jobs.same_anf_job_url(
            "http://anfintbd.com/careers/?anf_job=8636"
        ))
        self.assertFalse(collect_jobs.same_anf_job_url(
            "https://anfintbd.com/careers/?anf_job=abc"
        ))
        self.assertFalse(collect_jobs.same_anf_job_url(
            "https://anfintbd.com/apply/?anf_job=8636"
        ))

    def test_anf_detail_parser_requires_active_deadline_and_extracts_location(self):
        html = """
        <html><body>
          <h2>Apply for Marketing Promotion Officer (MPO)</h2>
          <p>Sirajganj: Rayganj &amp; Tarash; Pabna: Faridpur &amp; Bhangura; Natore; Naogaon; Rajshahi</p>
          <p>Application Deadline: 2026-12-10 · 11:59 PM (Bangladesh time)</p>
          <p>Department: Sales &amp; Marketing</p>
        </body></html>
        """
        soup = collect_jobs.BeautifulSoup(html, "html.parser")
        job = collect_jobs.parse_anf_job_detail(
            soup, "https://anfintbd.com/careers/?anf_job=8636", date(2026, 12, 8)
        )
        self.assertIsNotNone(job)
        self.assertEqual(job["id"], "anf-8636")
        self.assertEqual(job["title"], "Marketing Promotion Officer (MPO)")
        self.assertEqual(job["division"], "rajshahi")
        self.assertEqual(job["deadline"], "2026-12-10")
        expired = collect_jobs.parse_anf_job_detail(
            soup, "https://anfintbd.com/careers/?anf_job=8636", date(2026, 12, 11)
        )
        self.assertIsNone(expired)

    @patch("scripts.collect_jobs.requests.get")
    def test_anf_collector_uses_only_detail_pages_from_official_listing(self, mocked_get):
        listing = """
        <html><body>
          <a href="/careers/?anf_job=8636">View &amp; Apply</a>
          <a href="/careers/?anf_job=8637">View &amp; Apply</a>
          <a href="https://anfintbd.com.attacker.example/careers/?anf_job=9999">Fake</a>
        </body></html>
        """
        mpo = """
        <html><body>
          <h2>Apply for Marketing Promotion Officer (MPO)</h2>
          <p>Sirajganj: Rayganj &amp; Tarash; Pabna; Natore; Naogaon; Rajshahi</p>
          <p>Application Deadline: 2026-12-10 · 11:59 PM (Bangladesh time)</p>
        </body></html>
        """
        tm = """
        <html><body>
          <h2>Apply for Territory Manager (TM)</h2>
          <p>Pabna and Joypurhat districts</p>
          <p>Application Deadline: 2026-12-10 · 11:59 PM (Bangladesh time)</p>
        </body></html>
        """
        mocked_get.side_effect = [FakeResponse(listing), FakeResponse(mpo), FakeResponse(tm)]
        found = {}
        count = collect_jobs.collect_anf_jobs(found, date(2026, 12, 8))
        self.assertEqual(count, 2)
        self.assertEqual(set(found), {"anf-8636", "anf-8637"})
        self.assertEqual(found["anf-8636"]["category"], "private")
        self.assertEqual(found["anf-8636"]["division"], "rajshahi")
        self.assertEqual(found["anf-8637"]["division"], "rajshahi")
        self.assertEqual(mocked_get.call_count, 3)


    def test_esdo_pdf_allowlist_only_accepts_official_vacancy_documents(self):
        self.assertTrue(collect_jobs.same_esdo_pdf_url(
            "https://datum.bd/ESDO/erp/HR/PDF/VacancyAnnouncement/0162613112022105308.pdf"
        ))
        self.assertFalse(collect_jobs.same_esdo_pdf_url(
            "https://datum.bd.attacker.example/ESDO/erp/HR/PDF/VacancyAnnouncement/a.pdf"
        ))
        self.assertFalse(collect_jobs.same_esdo_pdf_url(
            "http://datum.bd/ESDO/erp/HR/PDF/VacancyAnnouncement/a.pdf"
        ))
        self.assertFalse(collect_jobs.same_esdo_pdf_url(
            "https://datum.bd/other/file.pdf"
        ))

    def test_esdo_apply_url_accepts_only_the_official_recruitment_portal(self):
        self.assertTrue(collect_jobs.same_esdo_apply_url("https://datum.bd/ESDO/career/"))
        self.assertTrue(collect_jobs.same_esdo_apply_url("https://datum.bd/ESDO/career"))
        self.assertFalse(collect_jobs.same_esdo_apply_url("http://datum.bd/ESDO/career/"))
        self.assertFalse(collect_jobs.same_esdo_apply_url("https://datum.bd.attacker.example/ESDO/career/"))
        self.assertFalse(collect_jobs.same_esdo_apply_url("https://datum.bd/ESDO/other/"))

    def test_esdo_parser_extracts_deadline_location_and_vacancy_count(self):
        html = """
        <html><body>
          <article>
            <h3>Field Officer/Branch Manager</h3>
            <p>Vacancy</p><p>30 positions</p>
            <p>Location</p><p>Dhaka Division</p>
            <p>Published on</p><p>29 Nov 2026</p>
            <p>Application deadline</p><p>10 Dec 2026, 5:00 PM</p>
            <a href="https://datum.bd/ESDO/erp/HR/PDF/VacancyAnnouncement/0162613112022105308.pdf">Circular PDF</a>
          </article>
          <article>
            <h3>Site Engineer</h3>
            <p>Vacancy</p><p>1 position</p>
            <p>Location</p><p>Cox's Bazar</p>
            <p>Published on</p><p>5 Dec 2026</p>
            <p>Application deadline</p><p>12 Dec 2026, 5:00 PM</p>
            <p>Application Method</p><p>Online</p>
            <a href="https://datum.bd/ESDO/erp/HR/PDF/VacancyAnnouncement/0162613122022105309.pdf">Circular PDF</a>
            <a href="https://datum.bd/ESDO/career/">Apply Now</a>
          </article>
          <article>
            <h3>Expired position</h3>
            <p>Location</p><p>Dhaka</p>
            <p>Application deadline</p><p>01 Dec 2026, 5:00 PM</p>
            <a href="https://datum.bd/ESDO/erp/HR/PDF/VacancyAnnouncement/expired.pdf">Circular PDF</a>
          </article>
        </body></html>
        """
        soup = collect_jobs.BeautifulSoup(html, "html.parser")
        jobs = collect_jobs.parse_esdo_careers(soup, date(2026, 12, 8))
        self.assertEqual([job["title"] for job in jobs], ["Field Officer/Branch Manager", "Site Engineer"])
        self.assertEqual(jobs[0]["deadline"], "2026-12-10")
        self.assertEqual(jobs[0]["published_at"], "2026-11-29")
        self.assertEqual(jobs[0]["vacancy"], "30")
        self.assertEqual(jobs[0]["division"], "dhaka")
        self.assertEqual(jobs[1]["division"], "chattogram")
        self.assertEqual(jobs[1]["source_name"], "ESDO Careers (official)")
        self.assertEqual(jobs[1]["application_url"], "https://datum.bd/ESDO/career/")
        self.assertEqual(jobs[1]["application_method"], "Online")
        self.assertIsNone(jobs[0]["application_url"])


    @patch("scripts.collect_jobs.requests.get")
    def test_esdo_collector_repairs_corrupted_bengali_office_location(self, mocked_get):
        html = """
        <html><body><article>
          <h3>অফিস সহায়ক</h3>
          <p>Vacancy</p><p>1 position</p>
          <p>Location</p><p>ইএসিডও ঢাকা অíফস, আদাবর, ঢাকা-১২০৭।</p>
          <p>Published on</p><p>6 Dec 2026</p>
          <p>Application deadline</p><p>13 Dec 2026, 5:00 PM</p>
          <a href="https://datum.bd/ESDO/erp/HR/PDF/VacancyAnnouncement/office-assistant.pdf">Circular PDF</a>
        </article></body></html>
        """
        mocked_get.return_value = FakeResponse(html)
        found = {}
        count = collect_jobs.collect_esdo_jobs(found, date(2026, 12, 8))
        self.assertEqual(count, 1)
        self.assertIn("অফিস", found["esdo-office-assistant"]["location"])
        self.assertNotIn("অíফস", found["esdo-office-assistant"]["location"])


    def test_teletalk_notice_pdf_url_allowlist_accepts_only_official_circular_paths(self):
        self.assertTrue(collect_jobs.safe_teletalk_notice_pdf_url(
            "https://alljobs.teletalk.com.bd/media/public/uploads/governments/jobs/advertisement-1798017729192.pdf"
        ))
        self.assertTrue(collect_jobs.safe_teletalk_notice_pdf_url(
            "https://ccffd.teletalk.com.bd/docs/circular.pdf"
        ))
        self.assertFalse(collect_jobs.safe_teletalk_notice_pdf_url(
            "https://alljobs.teletalk.com.bd.attacker.example/media/public/uploads/governments/jobs/a.pdf"
        ))
        self.assertFalse(collect_jobs.safe_teletalk_notice_pdf_url(
            "https://alljobs.teletalk.com.bd/uploads/other/a.pdf"
        ))
        self.assertFalse(collect_jobs.safe_teletalk_notice_pdf_url(
            "http://alljobs.teletalk.com.bd/media/public/uploads/governments/jobs/a.pdf"
        ))

    def test_teletalk_notice_pdf_parser_finds_data_attributes_and_js_urls(self):
        page_url = "https://alljobs.teletalk.com.bd/exam-notices/15873"
        html = """
        <html><body>
          <button data-url="/media/public/uploads/governments/jobs/advertisement-1798017729192.pdf">
            View Circular
          </button>
        </body></html>
        """
        self.assertEqual(
            collect_jobs.teletalk_notice_pdf_from_html(html, page_url),
            "https://alljobs.teletalk.com.bd/media/public/uploads/governments/jobs/advertisement-1798017729192.pdf",
        )
        escaped_script = r'''
          <script>
            window.open("https:\/\/alljobs.teletalk.com.bd\/media\/public\/uploads\/governments\/jobs\/notice.pdf");
          </script>
        '''
        self.assertEqual(
            collect_jobs.teletalk_notice_pdf_from_html(escaped_script, page_url),
            "https://alljobs.teletalk.com.bd/media/public/uploads/governments/jobs/notice.pdf",
        )

    @patch("scripts.collect_jobs.requests.get")
    @patch("scripts.collect_jobs.render_official_page")
    @patch("scripts.collect_jobs.extract_teletalk_pdf_text", return_value=("যোগ্যতা " * 100))
    def test_teletalk_notice_fetch_renders_javascript_shell_before_giving_up(
        self, mocked_extract, mocked_render, mocked_get
    ):
        page_url = "https://alljobs.teletalk.com.bd/exam-notices/15873"
        pdf_url = "https://alljobs.teletalk.com.bd/media/public/uploads/governments/jobs/advertisement-1798017729192.pdf"
        rendered_html = ""

        class PdfResponse:
            url = pdf_url
            headers = {"content-type": "application/pdf"}
            content = b"%PDF-1.4 fake test PDF bytes"

            def raise_for_status(self):
                return None

        mocked_get.side_effect = [FakeResponse("<html><div id='app'></div></html>"), PdfResponse()]
        # The browser opens the official PDF in a separate tab after the
        # JavaScript-only "View Circular" button is clicked.
        mocked_render.return_value = (rendered_html, pdf_url)
        result = collect_jobs.fetch_teletalk_notice_group([{
            "job_code": "15873",
            "official_notice_page": page_url,
        }])

        self.assertEqual(result, (page_url, pdf_url, "যোগ্যতা " * 100, None))
        mocked_render.assert_called_once_with(
            page_url,
            {"alljobs.teletalk.com.bd"},
            click_text="View Circular",
        )
        mocked_extract.assert_called_once_with(b"%PDF-1.4 fake test PDF bytes")
        self.assertEqual(mocked_get.call_count, 2)


    @patch("scripts.collect_jobs.fetch_teletalk_notice_group")
    def test_verified_teletalk_pdf_is_kept_when_text_extraction_is_unavailable(self, mocked_fetch):
        page_url = "https://alljobs.teletalk.com.bd/exam-notices/15873"
        pdf_url = (
            "https://alljobs.teletalk.com.bd/media/public/uploads/governments/jobs/"
            "advertisement-1798017729192.pdf"
        )
        mocked_fetch.return_value = (
            page_url,
            pdf_url,
            None,
            "official circular has no selectable text; scanned PDFs are not OCR-processed",
        )
        jobs = [{
            "id": "teletalk-15873",
            "job_code": "15873",
            "title": "অফিস সহায়ক",
            "organization": "বন অধিদপ্তর",
            "source_name": "Teletalk Alljobs",
            "source_url": "https://ccffd.teletalk.com.bd/",
            "deadline": "2027-01-14",
        }]

        summary = collect_jobs.enrich_teletalk_job_details(jobs)

        self.assertEqual(summary["pdfs_found"], 1)
        self.assertEqual(summary["jobs_enriched"], 0)
        self.assertEqual(summary["failed"], 1)
        self.assertEqual(jobs[0]["official_notice_pdf_url"], pdf_url)
        self.assertNotIn("official_notice_verified", jobs[0])


if __name__ == "__main__":
    unittest.main()
