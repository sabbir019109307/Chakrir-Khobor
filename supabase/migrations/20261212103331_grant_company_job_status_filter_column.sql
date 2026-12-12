-- The public jobs query filters approved submissions by status.
-- RLS limits anon/authenticated visibility to approved rows.
grant select (status)
on public.company_job_submissions
to anon, authenticated;
