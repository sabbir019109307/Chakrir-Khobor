import unittest
from unittest.mock import Mock, patch

from scripts.collect_jobs import (
    align_extracted_notice_deadline_to_feed,
    extract_job_specific_notice_excerpt,
    fetch_teletalk_notice_group,
    is_approved_job_detail_url,
    parse_official_job_detail_sections,
    safe_teletalk_notice_page_url,
    safe_teletalk_notice_pdf_url,
    teletalk_application_portal_pdf_from_html,
    teletalk_notice_pdf_from_html,
)
from scripts.generate_job_pages import has_substantive_details


class OfficialJobDetailEnrichmentTests(unittest.TestCase):
    def setUp(self):
        self.html = """
        <!doctype html>
        <html><body>
          <nav><h2>Careers</h2><p>Generic navigation text.</p></nav>
          <main>
            <h1>Executive - Customer Experiences</h1>
            <section>
              <h2>About PulseTech</h2>
              <p>Company introduction only. This is not a job description.</p>
            </section>
            <section>
              <h2>Key Responsibilities:</h2>
              <p>7 responsibilities</p>
              <ul>
                <li>Handle customer calls professionally and provide accurate information about products and services.</li>
                <li>Respond to customer inquiries and complaints in a timely manner and maintain accurate records.</li>
                <li>Follow up with customers to ensure problems are resolved and service quality remains high.</li>
              </ul>
            </section>
            <section>
              <h2>Required Qualifications:</h2>
              <ol>
                <li>A minimum bachelor's degree from a recognized institution is required for this position.</li>
                <li>Strong Bangla communication skills and basic computer knowledge are required.</li>
              </ol>
            </section>
            <section>
              <h2>Required Skills:</h2>
              <ul>
                <li>Strong interpersonal communication and problem-solving ability.</li>
                <li>Good listening skills, teamwork, and a positive attitude.</li>
              </ul>
            </section>
            <section>
              <h2>What we offer</h2>
              <ul>
                <li>Festival bonuses, provident fund, health insurance, and subsidized lunch.</li>
              </ul>
            </section>
            <section>
              <h2>How to apply</h2>
              <p>Submit the application form with an accurate CV as a PDF through the official employer portal.</p>
            </section>
          </main>
          <footer><p>Copyright and footer navigation.</p></footer>
        </body></html>
        """

    def test_extracts_job_sections_but_not_company_intro_or_navigation(self):
        fields = parse_official_job_detail_sections(self.html)
        self.assertIn("responsibilities", fields)
        self.assertIn("requirements", fields)
        self.assertIn("benefits", fields)
        self.assertIn("how_to_apply", fields)
        self.assertNotIn("Generic navigation text", str(fields))
        self.assertNotIn("Company introduction only", str(fields))
        self.assertNotIn("Copyright and footer navigation", str(fields))

    def test_verified_responsibilities_and_qualifications_are_substantive(self):
        fields = parse_official_job_detail_sections(self.html)
        self.assertTrue(has_substantive_details(fields))

    def test_detail_urls_are_limited_to_official_job_routes(self):
        pulse = {"source_name": "PulseTech Careers (official)"}
        self.assertTrue(is_approved_job_detail_url(
            pulse,
            "https://pulsetechltd.com/careers/26-nov-26/executive-customer-experiences/",
        ))
        self.assertFalse(is_approved_job_detail_url(
            pulse,
            "https://example.com/careers/26-nov-26/executive-customer-experiences/",
        ))
        self.assertFalse(is_approved_job_detail_url(
            pulse,
            "https://pulsetechltd.com/careers/",
        ))

        brac = {"source_name": "BRAC Careers (official)"}
        self.assertTrue(is_approved_job_detail_url(
            brac,
            "https://careers.brac.net/jobs/assistant-manager-operations-3245",
        ))
        self.assertFalse(is_approved_job_detail_url(
            brac,
            "https://careers.brac.net/about/",
        ))

    def test_teletalk_application_portal_is_not_treated_as_a_job_detail(self):
        teletalk = {"source_name": "Teletalk Alljobs"}
        self.assertFalse(is_approved_job_detail_url(
            teletalk,
            "https://pmgcc.teletalk.com.bd/",
        ))



class TeletalkOfficialCircularTests(unittest.TestCase):
    def test_only_official_teletalk_notice_and_pdf_urls_are_accepted(self):
        self.assertTrue(safe_teletalk_notice_page_url(
            "https://alljobs.teletalk.com.bd/exam-notices/15436"
        ))
        self.assertFalse(safe_teletalk_notice_page_url(
            "https://example.com/exam-notices/15436"
        ))
        self.assertFalse(safe_teletalk_notice_page_url(
            "https://alljobs.teletalk.com.bd/jobs/government/1181"
        ))
        self.assertTrue(safe_teletalk_notice_pdf_url(
            "https://alljobs.teletalk.com.bd/media/public/uploads/governments/jobs/advertisement-123.pdf"
        ))
        self.assertFalse(safe_teletalk_notice_pdf_url(
            "https://example.com/media/public/uploads/governments/jobs/advertisement-123.pdf"
        ))
        self.assertFalse(safe_teletalk_notice_pdf_url(
            "https://alljobs.teletalk.com.bd/media/other/file.pdf"
        ))
        self.assertTrue(safe_teletalk_notice_pdf_url(
            "https://acc.teletalk.com.bd/docs/ACC20261210.pdf"
        ))
        self.assertTrue(safe_teletalk_notice_pdf_url(
            "https://splalmonirhat.teletalk.com.bd/docs/20261115.pdf"
        ))
        self.assertFalse(safe_teletalk_notice_pdf_url(
            "https://example.com/docs/circular.pdf"
        ))
        self.assertFalse(safe_teletalk_notice_pdf_url(
            "https://teletalk.com.bd/docs/circular.pdf"
        ))

    def test_application_portal_pdf_prefers_one_same_host_docs_circular(self):
        html = """
        <html><body>
          <a href="/docs/20261213.pdf">4714/E circular</a>
          <a href="https://evil.example/docs/fake.pdf">Other link</a>
        </body></html>
        """
        self.assertEqual(
            teletalk_application_portal_pdf_from_html(
                html, "https://spmanikganj.teletalk.com.bd/circulars.php"
            ),
            "https://spmanikganj.teletalk.com.bd/docs/20261213.pdf",
        )

        multiple = """
        <html><body>
          <a href="/docs/old.pdf">Old</a>
          <a href="/docs/current.pdf">Current</a>
        </body></html>
        """
        self.assertIsNone(
            teletalk_application_portal_pdf_from_html(
                multiple, "https://spmanikganj.teletalk.com.bd/circulars.php"
            )
        )
        self.assertIsNone(
            teletalk_application_portal_pdf_from_html(
                html, "https://example.com/circulars.php"
            )
        )

    def test_notice_page_parser_uses_only_official_government_pdf_links(self):
        html = """
        <html><body>
          <a href="https://acc.teletalk.com.bd/docs/ACC20261210.pdf">View Circular</a>
          <a href="https://evil.example/steal.pdf">View Circular</a>
        </body></html>
        """
        found = teletalk_notice_pdf_from_html(
            html, "https://alljobs.teletalk.com.bd/exam-notices/15436"
        )
        self.assertEqual(
            found,
            "https://acc.teletalk.com.bd/docs/ACC20261210.pdf",
        )

    def test_broken_application_portal_pdf_falls_back_to_official_alljobs_copy(self):
        notice_url = "https://alljobs.teletalk.com.bd/exam-notices/15686"
        portal_url = "https://spbandarban.teletalk.com.bd/circulars.php"
        broken_portal_pdf = "https://spbandarban.teletalk.com.bd/docs/20261213.pdf"
        alljobs_pdf = (
            "https://alljobs.teletalk.com.bd/media/public/uploads/governments/jobs/"
            "advertisement-15686.pdf"
        )

        notice_response = Mock()
        notice_response.url = notice_url
        notice_response.text = f'<a href="{alljobs_pdf}">View Circular</a>'
        notice_response.raise_for_status.return_value = None

        portal_response = Mock()
        portal_response.url = portal_url
        portal_response.text = f'<a href="{broken_portal_pdf}">Circular</a>'
        portal_response.raise_for_status.return_value = None

        broken_response = Mock()
        broken_response.url = broken_portal_pdf
        broken_response.raise_for_status.side_effect = RuntimeError("404 Not Found")

        mirror_response = Mock()
        mirror_response.url = alljobs_pdf
        mirror_response.headers = {"content-type": "application/pdf"}
        mirror_response.content = b"%PDF-1.4 test document"
        mirror_response.raise_for_status.return_value = None

        with patch(
            "scripts.collect_jobs.requests.get",
            side_effect=[
                notice_response,
                portal_response,
                broken_response,
                mirror_response,
            ],
        ), patch(
            "scripts.collect_jobs.extract_teletalk_pdf_text",
            return_value="অফিসিয়াল নিয়োগ বিজ্ঞপ্তির বিস্তারিত " * 30,
        ):
            page_url, pdf_url, pdf_text, error = fetch_teletalk_notice_group([{
                "job_code": "15686",
                "official_notice_page": notice_url,
                "source_url": "https://spbandarban.teletalk.com.bd/index.php",
            }])

        self.assertEqual(page_url, notice_url)
        self.assertEqual(pdf_url, alljobs_pdf)
        self.assertTrue(pdf_text)
        self.assertIsNone(error)

    def test_extracted_deadline_year_is_aligned_to_official_teletalk_feed(self):
        raw = (
            "অনলাইনে আবেদন শুরু হবে ১৭/১২/২০২৬ এবং শেষ হবে "
            "১৬/০১/২০২৬ তারিখ বিকাল ৫:০০টায়।"
        )
        corrected = align_extracted_notice_deadline_to_feed(raw, "2027-01-16")
        self.assertIn("শেষ হবে ১৬/০১/২০২৭", corrected)
        self.assertNotIn("শেষ হবে ১৬/০১/২০২৬", corrected)

    def test_deadline_alignment_only_changes_year_when_day_and_month_match(self):
        already_correct = "শেষ হবে ১৬/০১/২০২৭ তারিখ বিকাল ৫:০০টায়।"
        different_day = "শেষ হবে ১৫/০১/২০২৬ তারিখ বিকাল ৫:০০টায়।"
        self.assertEqual(
            align_extracted_notice_deadline_to_feed(already_correct, "2027-01-16"),
            already_correct,
        )
        self.assertEqual(
            align_extracted_notice_deadline_to_feed(different_day, "2027-01-16"),
            different_day,
        )
        self.assertEqual(
            align_extracted_notice_deadline_to_feed("কোন শেষ তারিখ নেই", "2027-01-16"),
            "কোন শেষ তারিখ নেই",
        )
        self.assertIsNone(
            align_extracted_notice_deadline_to_feed(None, "2027-01-16")
        )

    def test_post_specific_excerpt_requires_matching_title_and_real_conditions(self):
        long_text = (
            "সরকারি নিয়োগ বিজ্ঞপ্তি। Office Assistant পদে নিয়োগ দেওয়া হবে। "
            "শিক্ষাগত যোগ্যতা: স্বীকৃত বোর্ড হতে উচ্চ মাধ্যমিক সার্টিফিকেট বা সমমানের পরীক্ষায় উত্তীর্ণ। "
            "বয়সসীমা, বেতন গ্রেড, আবেদন ফি, প্রয়োজনীয় কাগজপত্র এবং আবেদনপদ্ধতি বিজ্ঞপ্তি অনুযায়ী নির্ধারিত হবে। "
            "প্রার্থীকে নির্ধারিত সময়ের মধ্যে অনলাইনে আবেদন সম্পন্ন করতে হবে। "
        ) * 5
        job = {"title": "Office Assistant", "title_en": "Office Assistant"}
        excerpt = extract_job_specific_notice_excerpt(long_text, job)
        self.assertIsNotNone(excerpt)
        self.assertIn("Office Assistant", excerpt)
        self.assertIn("শিক্ষাগত যোগ্যতা", excerpt)

        unrelated = extract_job_specific_notice_excerpt(
            long_text, {"title": "Driver", "title_en": "Motor Driver"}
        )
        self.assertIsNone(unrelated)

    def test_verified_teletalk_pdf_excerpt_can_make_detail_page_indexable(self):
        from scripts.generate_job_pages import has_substantive_details, render

        job = {
            "id": "teletalk-15436",
            "title": "Office Assistant",
            "organization": "Example Government Office",
            "category": "government",
            "source_name": "Teletalk Alljobs",
            "source_url": "https://pmgcc.teletalk.com.bd/",
            "official_notice_page": "https://alljobs.teletalk.com.bd/exam-notices/15436",
            "official_notice_pdf_url": "https://alljobs.teletalk.com.bd/media/public/uploads/governments/jobs/advertisement-123.pdf",
            "official_notice_verified": True,
            "official_notice_text": (
                "Office Assistant. শিক্ষাগত যোগ্যতা: স্বীকৃত বোর্ড হতে উচ্চ মাধ্যমিক বা সমমান। "
                "বয়সসীমা ১৮ থেকে ৩২ বছর। বেতন গ্রেড ও আবেদনপদ্ধতি বিজ্ঞপ্তি অনুযায়ী। "
            ) * 5,
        }
        self.assertTrue(has_substantive_details(job))
        page = render(job, "teletalk-15436")
        self.assertIn('name="robots" content="index,follow"', page)
        self.assertIn("সরকারি মূল বিজ্ঞপ্তি থেকে সংগৃহীত তথ্য", page)
        self.assertIn(job["official_notice_pdf_url"], page)
        self.assertIn(job["official_notice_page"], page)



    def test_official_pdf_link_is_rendered_even_when_pdf_text_is_unavailable(self):
        from scripts.generate_job_pages import render

        pdf_url = (
            "https://alljobs.teletalk.com.bd/media/public/uploads/governments/jobs/"
            "advertisement-123.pdf"
        )
        job = {
            "id": "teletalk-15436",
            "title": "Office Assistant",
            "organization": "Example Government Office",
            "category": "government",
            "source_name": "Teletalk Alljobs",
            "source_url": "https://pmgcc.teletalk.com.bd/",
            "official_notice_page": "https://alljobs.teletalk.com.bd/exam-notices/15436",
            "official_notice_pdf_url": pdf_url,
        }
        page = render(job, "teletalk-15436")
        self.assertIn(pdf_url, page)
        self.assertIn("অফিসিয়াল Teletalk PDF পাওয়া গেছে", page)
        self.assertIn('name="robots" content="noindex,follow"', page)



if __name__ == "__main__":
    unittest.main()
