from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def inline_scripts(html: str):
    parts = re.split(r"<script([^>]*)>", html, flags=re.IGNORECASE)
    for index in range(1, len(parts), 2):
        attributes = parts[index]
        source = parts[index + 1].split("</script>", 1)[0]
        if source.strip():
            lowered = attributes.lower()
            is_module = 'type="module"' in lowered or "type='module'" in lowered
            has_type = "type=" in lowered
            is_javascript_type = is_module or 'type="text/javascript"' in lowered or "type='text/javascript'" in lowered or 'type="application/javascript"' in lowered or "type='application/javascript'" in lowered
            if has_type and not is_javascript_type:
                continue
            yield source, is_module

class FrontendContractTests(unittest.TestCase):
    def test_division_filters_use_the_same_location_resolver_for_counts_and_results(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("function getJobDivision(job)", html)
        self.assertIn("getJobDivision(j)===activeDivision", html)
        self.assertIn("getJobDivision(j)===key", html)
        self.assertIn("location:[row.workplace,row.district].filter(Boolean).join(', ')", html)
        self.assertIn("Work location not specified in notice", html)
        self.assertIn("Division counts include only jobs with confirmed locations.", html)


    def test_jobs_without_confirmed_division_have_a_dedicated_filter(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('data-division="unknown"', html)
        self.assertIn('id="count-unknown"', html)
        self.assertIn("activeDivision==='unknown'?!getJobDivision(j)", html)
        self.assertIn("valid.filter(j=>!getJobDivision(j)).length", html)
        self.assertIn("Division not specified", html)


    def test_header_and_footer_use_the_same_full_brand_logo(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('class="logo brand-logo-img" src="./brand-logo.svg"', html)
        self.assertIn('<div class="footbrand"><img src="./brand-logo.svg"', html)
        self.assertNotIn('<div class="footbrand"><img src="./app-icon-192.png"', html)
        self.assertIn(".footbrand img{display:block;width:min(190px,100%)", html)
        for page in ("candidate.html", "company-jobs.html"):
            page_html = (ROOT / page).read_text(encoding="utf-8")
            self.assertIn('<img src="./brand-logo.svg" alt="চাকরির খবর"', page_html)
            self.assertNotIn('<img src="./brand-icon.svg" alt="" width="40" height="40">', page_html)

    def test_english_language_startup_does_not_render_before_app_initialization(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("let appReady=false,initialLanguage='bn';", html)
        self.assertIn("initialLanguage=localStorage.getItem('chakri-language')==='en'?'en':'bn'", html)
        self.assertIn("if(appReady){updateDivisionHeading();renderAutomaticJobs();renderBpscUpdates();}", html)
        self.assertNotIn("if(savedLang==='en')setLang('en')", html)
        startup = html.find("appReady=true;")
        language = html.find("setLang(initialLanguage)", startup)
        division = html.find("updateDivisionHeading();", language)
        jobs = html.find("loadAutomaticJobs();", division)
        self.assertGreaterEqual(startup, 0)
        self.assertGreater(language, startup)
        self.assertGreater(division, language)
        self.assertGreater(jobs, division)

    def test_anfinternational_official_source_is_allowed_for_job_cards(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("host==='anfintbd.com'", html)
        self.assertIn("host.endsWith('.anfintbd.com')", html)

    def test_fakir_group_official_career_source_is_allowed_for_job_cards(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("host==='career.fakirgroup.com'", html)
        self.assertIn("host.endsWith('.career.fakirgroup.com')", html)

    def test_esdo_apply_portal_is_separate_from_circular_pdf_link(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("esdoApplication=host==='datum.bd'", html)
        self.assertIn("url.pathname==='/ESDO/career/'", html)
        self.assertIn("url.pathname==='/ESDO/career'", html)
        self.assertIn("job.application_url&&trustedJobSource(job.application_url", html)
        self.assertIn("'অনলাইনে আবেদন':'Apply online'", html)

    def test_esdo_circular_pdf_links_are_limited_to_official_vacancy_path(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("host==='datum.bd'", html)
        self.assertIn("/ESDO/erp/HR/PDF/VacancyAnnouncement/", html)
        self.assertIn("url.pathname.toLowerCase().endsWith('.pdf')", html)

    def test_candidate_alerts_are_scoped_and_allow_verified_private_sources(self):
        html = (ROOT / "candidate.html").read_text(encoding="utf-8")
        self.assertIn(".from('job_alerts').select('*').eq('user_id',currentUser.id)", html)
        self.assertIn("url.protocol==='https:'", html)
        self.assertIn("!url.username&&!url.password", html)

    def test_switching_job_type_clears_selected_district_heading(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("activeDistrict='';$('districtFilter').value=''", html)
        self.assertIn("updateDivisionHeading();renderAutomaticJobs();", html)

    def test_district_filter_uses_only_confirmed_district_metadata(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="districtFilter"', html)
        self.assertIn("function getJobDistricts(job)", html)
        self.assertIn("activeDistrict", html)
        self.assertIn("getJobDistricts(j).includes(activeDistrict)", html)
        self.assertIn("updateDistrictOptions(valid)", html)
        self.assertIn("districts.join(' ')", html)

    def test_job_cards_display_location_or_the_detected_division(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("job.location||job.workplace||job.district||divisionLabels[divisionKey]", html)
        self.assertIn("const locationMarkup=jobLocation?", html)
        self.assertIn("</small>'+locationMarkup+(vacancy?", html)

    def test_candidate_applications_access_policies_support_owner_update_and_delete(self):
        migration = ROOT / "supabase/migrations/20261212102759_candidate_applications_owner_update_delete_and_disable_legacy_matcher.sql"
        sql = migration.read_text(encoding="utf-8")
        self.assertIn('for update\nto authenticated', sql)
        self.assertIn('for delete\nto authenticated', sql)
        self.assertIn('using ((select auth.uid()) = user_id)', sql)
        self.assertIn("cron.unschedule(old_job_id)", sql)
        self.assertIn("match-cv-jobs-every-30-minutes", sql)

    def test_company_job_feed_uses_publishable_key_without_bearer_key(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("headers:{apikey:'sb_publishable_EinzyTp1ud-_CPxRz0KVzg_uCAExLyn'}", html)
        self.assertNotIn("Authorization:'Bearer sb_publishable_", html)

    def test_company_job_insert_policy_allows_pending_submission_without_public_pending_read(self):
        migration = ROOT / "supabase/migrations/20261212105234_fix_company_job_public_insert_rls_policy.sql"
        sql = migration.read_text(encoding="utf-8")
        self.assertIn("for insert", sql)
        self.assertIn("to anon, authenticated", sql)
        self.assertIn("with check (true)", sql)
        self.assertIn("cannot INSERT status or moderation columns", sql)

    def test_company_job_public_access_is_limited_to_safe_fields(self):
        migration = ROOT / "supabase/migrations/20261212103142_least_privilege_company_jobs_and_candidate_api_grants.sql"
        sql = migration.read_text(encoding="utf-8")
        self.assertIn("grant insert on public.company_job_submissions to anon, authenticated", sql)
        self.assertIn("grant select (", sql)
        self.assertNotIn("contact_email", sql.split("grant select (", 1)[1].split(") on public.company_job_submissions", 1)[0])
        self.assertIn("using (status = 'approved')", sql)
        self.assertIn("with check (status = 'pending')", sql)

    def test_company_job_submitter_cannot_set_internal_review_fields(self):
        migration = ROOT / "supabase/migrations/20261212103403_restrict_company_job_public_insert_columns.sql"
        sql = migration.read_text(encoding="utf-8").lower()
        self.assertIn("revoke insert on table public.company_job_submissions", sql)
        insert_columns = sql.split("grant insert (", 1)[1].split(")", 1)[0]
        for forbidden in ("status", "review_note", "reviewed_at", "published_at", "id"):
            self.assertNotIn(forbidden, insert_columns)
        self.assertIn("contact_email", insert_columns)
        self.assertIn("source_url", insert_columns)

    def test_cv_dashboard_excludes_expired_matches_and_alerts(self):
        html = (ROOT / "candidate.html").read_text(encoding="utf-8")
        self.assertIn("m.application_id===a.id&&(!m.deadline||new Date(m.deadline+'T00:00:00')>=today)", html)
        self.assertIn("appById.has(a.application_id)&&(!a.deadline||new Date(a.deadline+'T00:00:00')>=today)", html)

    def test_application_aware_cv_matcher_includes_approved_company_jobs(self):
        migration = ROOT / "supabase/migrations/20261212104524_include_approved_company_jobs_in_cv_matching.sql"
        sql = migration.read_text(encoding="utf-8")
        self.assertIn("public.company_job_submissions", sql)
        self.assertIn("s.status = 'approved'", sql)
        self.assertIn("s.deadline >= current_date", sql)
        self.assertIn("'company-' || s.id::text", sql)
        self.assertIn("coalesce(s.application_url, s.source_url)", sql)
        self.assertIn("public.candidate_cv_matches", sql)

    def test_signup_and_cv_delete_language_use_document_lang(self):
        html = (ROOT / "candidate.html").read_text(encoding="utf-8")
        self.assertIn("const lang=document.documentElement.lang==='en'?'en':'bn';", html)
        self.assertIn("password=$('password').value,lang=document.documentElement.lang==='en'?'en':'bn';", html)
        self.assertNotIn("const lang=localStorage.getItem('chakri-language')==='en'?'en':'bn';", html)

    def test_signup_requires_a_strong_password_before_auth_request(self):
        html = (ROOT / "candidate.html").read_text(encoding="utf-8")
        self.assertIn('minlength="12"', html)
        self.assertIn("password.length<12", html)
        self.assertIn("!/[a-z]/.test(password)", html)
        self.assertIn("!/[A-Z]/.test(password)", html)
        self.assertIn("!/[0-9]/.test(password)", html)
        self.assertIn("!/[^A-Za-z0-9]/.test(password)", html)
        self.assertIn("supabase.auth.signUp({email,password", html)

    def test_candidate_can_delete_one_cv_without_deleting_other_profiles(self):
        html = (ROOT / "candidate.html").read_text(encoding="utf-8")
        self.assertIn("data-delete-cv=\"'+escapeHtml(a.id)+'\">", html)
        self.assertIn("supabase.rpc('delete_candidate_application',{p_application_id:appId})", html)
        self.assertIn("supabase.storage.from('candidate-cvs').remove([cvPath])", html)
        self.assertIn("Promise.all([loadCvDashboard(),loadAlerts()])", html)

    def test_scheduled_cv_matcher_requires_explicit_candidate_consent(self):
        migration = ROOT / "supabase/migrations/20261212104955_require_candidate_consent_for_cv_matching.sql"
        sql = migration.read_text(encoding="utf-8")
        self.assertIn("from public.candidate_applications where consent_at is not null loop", sql)
        self.assertIn("public.candidate_cv_matches", sql)
        self.assertIn("public.job_alerts", sql)

    def test_obsolete_profile_alert_index_is_removed(self):
        migration = ROOT / "supabase/migrations/20261212105025_remove_obsolete_profile_alert_index.sql"
        sql = migration.read_text(encoding="utf-8")
        self.assertIn("drop index if exists public.candidate_profiles_alerts_idx", sql)

    def test_cv_and_account_deletion_use_owner_scoped_atomic_database_functions(self):
        html = (ROOT / "candidate.html").read_text(encoding="utf-8")
        self.assertIn("supabase.rpc('delete_candidate_application',{p_application_id:appId})", html)
        self.assertIn("supabase.rpc('delete_my_candidate_data')", html)
        self.assertNotIn("for(const table of ['push_subscriptions','job_alerts','candidate_applications','candidate_profiles'])", html)

    def test_atomic_cv_delete_clears_profile_copy_and_cascades_matches_and_alerts(self):
        migration = ROOT / "supabase/migrations/20261212110943_atomic_candidate_cv_and_account_data_deletion.sql"
        sql = migration.read_text(encoding="utf-8")
        self.assertIn("create or replace function public.delete_candidate_application", sql.lower())
        self.assertIn("set search_path = ''", sql.lower())
        self.assertIn("update public.candidate_profiles", sql)
        self.assertIn("delete from public.candidate_applications", sql)
        self.assertIn("grant execute on function public.delete_candidate_application(uuid) to authenticated", sql)
        self.assertIn("grant execute on function public.delete_my_candidate_data() to authenticated", sql)
        self.assertIn("delete from public.push_subscriptions", sql)
        self.assertIn("delete from public.candidate_profiles", sql)

    def test_delete_all_removes_legacy_alerts_without_application_links(self):
        migration = ROOT / "supabase/migrations/20261212111122_delete_orphan_candidate_job_alerts_with_account_data.sql"
        sql = migration.read_text(encoding="utf-8")
        self.assertIn("delete from public.candidate_applications", sql)
        self.assertIn("delete from public.job_alerts where user_id=v_user_id", sql)
        self.assertIn("delete from public.push_subscriptions", sql)
        self.assertIn("delete from public.candidate_profiles", sql)
        self.assertIn("grant execute on function public.delete_my_candidate_data() to authenticated", sql)

    def test_candidate_deletion_functions_use_invoker_security(self):
        migration = ROOT / "supabase/migrations/20261212111225_use_invoker_security_for_candidate_data_deletion.sql"
        sql = migration.read_text(encoding="utf-8").lower()
        self.assertEqual(sql.count("security invoker"), 2)
        self.assertNotIn("security definer", sql)
        self.assertIn("revoke all on function public.delete_candidate_application(uuid)", sql)
        self.assertIn("grant execute on function public.delete_my_candidate_data() to authenticated", sql)

    def test_company_cv_matches_keep_the_original_source_url(self):
        migration = ROOT / "supabase/migrations/20261212111602_preserve_company_source_url_for_cv_match_cards.sql"
        sql = migration.read_text(encoding="utf-8")
        self.assertIn("'source_url', s.source_url", sql)
        self.assertNotIn("coalesce(s.application_url, s.source_url)", sql)

    def test_candidate_profile_cannot_save_without_matching_information(self):
        html = (ROOT / "candidate.html").read_text(encoding="utf-8")
        self.assertIn("if(!$('fullName').value.trim()||(!cvTextInput&&!skillsInput.length&&!keywordsInput.length))", html)

    def test_about_and_contact_pages_are_bilingual_and_listed_in_sitemap(self):
        for filename, route in (("about.html", "about"), ("contact.html", "contact")):
            page = (ROOT / filename).read_text(encoding="utf-8")
            self.assertIn('<meta name="description"', page)
            self.assertIn(f'<link rel="canonical" href="https://chakrir-khobor.pages.dev/{route}">', page)
            self.assertIn('data-bn=', page)
            self.assertIn('data-en=', page)
            self.assertIn("document.title=lang==='bn'?", page)
        homepage = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="./about"', homepage)
        self.assertIn('href="./contact"', homepage)
        sitemap = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn("https://chakrir-khobor.pages.dev/about</loc>", sitemap)
        self.assertIn("https://chakrir-khobor.pages.dev/contact</loc>", sitemap)
        self.assertIn("<loc>https://chakrir-khobor.pages.dev/contact</loc><lastmod>2026-12-19</lastmod>", sitemap)

    def test_ads_txt_matches_the_single_homepage_adsense_loader(self):
        ads = (ROOT / "ads.txt").read_text(encoding="utf-8").strip()
        self.assertEqual(
            ads,
            "google.com, pub-3067558202989023, DIRECT, f08c47fec0942fa0",
        )
        homepage = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertEqual(
            homepage.count("adsbygoogle.js?client=ca-pub-3067558202989023"),
            1,
        )
        self.assertEqual(homepage.count("ca-pub-3067558202989023"), 1)

    def test_service_worker_shell_includes_all_public_information_pages(self):
        worker = (ROOT / "sw.js").read_text(encoding="utf-8")
        for page in ("career-guide.html", "about.html", "contact.html", "privacy.html", "terms.html"):
            self.assertIn(f"'./{page}'", worker)

    def test_about_and_contact_titles_and_descriptions_are_localised(self):
        expected = {
            "about.html": ("About us | Chakrir Khobor", "Learn about Chakrir Khobor"),
            "contact.html": ("Contact | Chakrir Khobor", "Contact Chakrir Khobor to report"),
        }
        for filename, (english_title, english_description) in expected.items():
            page = (ROOT / filename).read_text(encoding="utf-8")
            self.assertIn(english_title, page)
            self.assertIn(english_description, page)
            self.assertIn("document.title=lang==='bn'?", page)
            self.assertIn("description.content=lang==='bn'?", page)

    def test_privacy_policy_explains_regional_consent_requirements(self):
        policy = (ROOT / "privacy.html").read_text(encoding="utf-8")
        self.assertIn("Google-certified Consent Management Platform", policy)
        self.assertIn("Transparency and Consent Framework", policy)
        self.assertIn("support.google.com/adsense/answer/13554116", policy)
        self.assertIn("Google Fonts", policy)
        self.assertIn("jsDelivr CDN", policy)
        self.assertIn("Google Fonts", policy.split("const dict=", 1)[1])
        self.assertIn("Google's CMP requirements", policy)

    def test_service_worker_cache_version_refreshes_after_ui_update(self):
        worker = (ROOT / "sw.js").read_text(encoding="utf-8")
        match = re.search(r"chakrir-khobor-shell-v(\d+)", worker)
        self.assertIsNotNone(match, "Service worker cache version is missing")
        self.assertGreaterEqual(int(match.group(1)), 14)
        self.assertIn("cache:'reload'", worker)

    def test_all_inline_javascript_parses_with_node(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is not installed in this test environment")

        files = ["index.html", "candidate.html", "company-jobs.html", "career-guide.html", "about.html", "contact.html", "privacy.html", "terms.html", "admin-reports.html"]
        with tempfile.TemporaryDirectory() as temp_dir:
            for filename in files:
                html = (ROOT / filename).read_text(encoding="utf-8")
                scripts = list(inline_scripts(html))
                self.assertTrue(scripts, f"No inline scripts found in {filename}")
                for index, (source, is_module) in enumerate(scripts):
                    suffix = ".mjs" if is_module else ".js"
                    script_path = Path(temp_dir) / f"{Path(filename).stem}-{index}{suffix}"
                    script_path.write_text(source, encoding="utf-8")
                    result = subprocess.run(
                        [node, "--check", str(script_path)],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(
                        result.returncode,
                        0,
                        f"JavaScript syntax error in {filename}:\n{result.stderr}",
                    )

            service_worker = ROOT / "sw.js"
            result = subprocess.run(
                [node, "--check", str(service_worker)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)



    def test_user_reports_are_submitted_inside_the_website(self):
        contact = (ROOT / "contact.html").read_text(encoding="utf-8")
        report = (ROOT / "report.html").read_text(encoding="utf-8")
        function = (ROOT / "supabase/functions/submit-website-report/index.ts").read_text(encoding="utf-8")
        migration = (ROOT / "supabase/migrations/20261218214818_create_website_reports.sql").read_text(encoding="utf-8").lower()
        self.assertIn('href="./report"', contact)
        self.assertNotIn("github.com/sabbir019109307/Chakrir-Khobor/issues/new", contact)
        self.assertIn("submit-website-report", report)
        worker = (ROOT / "sw.js").read_text(encoding="utf-8")
        self.assertRegex(worker, r"chakrir-khobor-shell-v\d+")
        self.assertIn("'./report'", worker)
        self.assertNotIn("'./report.html'", worker)
        cache_version = re.search(r"chakrir-khobor-shell-v(\d+)", worker)
        self.assertIsNotNone(cache_version)
        self.assertGreaterEqual(int(cache_version.group(1)), 85)
        self.assertIn("website_reports", function)
        self.assertIn("alter table public.website_reports enable row level security", migration)
        self.assertIn("revoke all on table public.website_reports from public, anon, authenticated", migration)


    def test_admin_dashboard_marks_fixed_reports_as_resolved_in_bengali(self):
        page = (ROOT / "site-admin.html").read_text(encoding="utf-8")
        self.assertIn("function monitorIssueResolution", page)
        self.assertIn("label:'সমাধান হয়েছে'", page)
        self.assertIn("label:'এখনও সমস্যা আছে'", page)
        self.assertIn("resolved:'সমাধান হয়েছে'", page)
        self.assertIn("statusClasses={pending:'warn',reviewing:'info',resolved:'resolved'", page)
        self.assertIn("কাজ শেষ হলে অবস্থা “সমাধান হয়েছে” করুন", page)

    def test_website_report_admin_requires_owner_metadata_and_private_page(self):
        page = (ROOT / "admin-reports.html").read_text(encoding="utf-8")
        function = (ROOT / "supabase/functions/manage-website-reports/index.ts").read_text(encoding="utf-8")
        self.assertIn('name="robots" content="noindex,nofollow,noarchive"', page)
        self.assertIn('signInWithPassword', page)
        self.assertIn('manage-website-reports', page)
        self.assertIn('user.app_metadata?.site_admin !== true', function)
        self.assertIn('select("id,report_type,page_url,job_reference,reporter_email,details,status,created_at"', function)
        self.assertNotIn('ip_hash', function)


    def test_privacy_policy_discloses_private_website_report_data(self):
        policy = (ROOT / "privacy.html").read_text(encoding="utf-8")
        self.assertIn("ব্যবহারকারীর রিপোর্ট", policy)
        self.assertIn("SHA-256", policy)
        self.assertIn("সর্বশেষ হালনাগাদ: ১৯ ডিসেম্বর ২০২৬", policy)
        self.assertIn("User reports", policy)
        self.assertIn("সাইট-মালিকের অনুমোদিত অ্যাডমিন প্যানেলে", policy)
        self.assertIn("Only the site owner can view reports through the restricted admin dashboard.", policy)
        self.assertIn("Last updated: 19 December 2026", policy)


    def test_job_reports_stay_inside_the_website_and_prefill_the_report_form(self):
        homepage = (ROOT / "index.html").read_text(encoding="utf-8")
        report = (ROOT / "report.html").read_text(encoding="utf-8")
        self.assertIn("const reportUrl='./report?type=incorrect_job&page='", homepage)
        self.assertNotIn("./report.html", homepage)
        self.assertIn('href="./report" data-bn="সমস্যা জানান"', homepage)
        self.assertIn('href="./report" data-bn="⚑ সমস্যা জানান"', homepage)
        self.assertIn("encodeURIComponent(reportReference)", homepage)
        self.assertNotIn("github.com/sabbir019109307/Chakrir-Khobor/issues/new", homepage)
        self.assertIn("const reportParams=new URLSearchParams(location.search)", report)
        self.assertIn("allowedReportTypes.has(incomingType)", report)
        self.assertIn("reportParams.get('job')", report)
        self.assertIn("reportParams.get('page')", report)
        self.assertIn("submit-website-report", report)



    def test_public_report_copy_does_not_mention_github(self):
        report = (ROOT / "report.html").read_text(encoding="utf-8")
        contact = (ROOT / "contact.html").read_text(encoding="utf-8")
        self.assertNotIn("রিপোর্ট পাঠাতে GitHub খুলতে হবে না", report)
        self.assertNotIn("You do not need to open GitHub", report)
        self.assertNotIn("GitHub-এ যাওয়ার প্রয়োজন নেই", contact)
        self.assertNotIn("You do not need to open GitHub", contact)
        self.assertNotIn("GitHub Issue", contact)
        self.assertNotIn("GitHub issue", contact)
        worker = (ROOT / "sw.js").read_text(encoding="utf-8")
        self.assertRegex(worker, r"chakrir-khobor-shell-v\d+")



    def test_collector_workflow_does_not_scrape_on_regular_ui_edits(self):
        workflow = (ROOT / ".github/workflows/collect-jobs.yml").read_text(encoding="utf-8")
        trigger_paths = workflow.split("    paths:", 1)[1].split("\n  workflow_dispatch:", 1)[0]
        self.assertIn("'scripts/collect_jobs.py'", trigger_paths)
        self.assertIn("'tests/**'", trigger_paths)
        for path in ("'*.html'", "'sw.js'", "'manifest.json'", "'scripts/validate_pages.py'"):
            self.assertNotIn(path, trigger_paths)
        self.assertIn('cron: "17 */3 * * *"', workflow)


if __name__ == "__main__":
    unittest.main()
