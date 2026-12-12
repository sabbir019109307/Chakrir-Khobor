-- Public/company users may insert only fields supplied by the submission form.
-- Server defaults and the BEFORE INSERT trigger set status and moderation fields.
revoke insert on table public.company_job_submissions
from anon, authenticated;

grant insert (
  company_name, registration_number, company_website,
  contact_name, contact_email, contact_phone,
  job_title, category, job_type, division, district, workplace,
  vacancy, salary, education, experience, deadline, description,
  application_url, source_url
)
on public.company_job_submissions
to anon, authenticated;
