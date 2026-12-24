import unittest

from scripts.collect_jobs import (
    is_approved_job_detail_url,
    parse_official_job_detail_sections,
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


if __name__ == "__main__":
    unittest.main()
