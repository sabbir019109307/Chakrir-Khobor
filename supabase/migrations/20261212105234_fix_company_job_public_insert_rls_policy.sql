-- New submissions are always forced to pending by the BEFORE INSERT trigger.
-- Anonymous/authenticated users cannot INSERT status or moderation columns, so
-- this policy must not require SELECT visibility of a pending row (public SELECT
-- is intentionally limited to approved vacancies).
drop policy if exists "Public can submit company jobs" on public.company_job_submissions;
create policy "Public can submit company jobs"
on public.company_job_submissions
for insert
to anon, authenticated
with check (true);
