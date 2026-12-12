-- Keep private candidate data inaccessible to anonymous clients and grant only
-- the operations used by the signed-in candidate dashboard.
revoke all on table
  public.candidate_applications,
  public.candidate_cv_matches,
  public.candidate_profiles,
  public.job_alerts,
  public.push_subscriptions
from public, anon, authenticated;

grant select, insert, update, delete on public.candidate_applications to authenticated;
grant select on public.candidate_cv_matches to authenticated;
grant select, insert, update, delete on public.candidate_profiles to authenticated;
grant select, delete on public.job_alerts to authenticated;
grant select, insert, update, delete on public.push_subscriptions to authenticated;

-- Public users can submit vacancies and read approved ones, but cannot read
-- submitter contact details or internal moderation fields.
revoke all on table public.company_job_submissions from public, anon, authenticated;
grant insert on public.company_job_submissions to anon, authenticated;
grant select (
  id, company_name, job_title, category, job_type, division, district,
  workplace, vacancy, salary, education, experience, deadline, description,
  application_url, source_url, submitted_at, published_at
) on public.company_job_submissions to anon, authenticated;

drop policy if exists "Public can submit company jobs" on public.company_job_submissions;
create policy "Public can submit company jobs"
on public.company_job_submissions
for insert
to anon, authenticated
with check (status = 'pending');

drop policy if exists "Public can view approved company jobs" on public.company_job_submissions;
create policy "Public can view approved company jobs"
on public.company_job_submissions
for select
to anon, authenticated
using (status = 'approved');

-- Support efficient CV-alert joins and application deletion cascades.
create index if not exists job_alerts_application_id_idx
on public.job_alerts(application_id);
