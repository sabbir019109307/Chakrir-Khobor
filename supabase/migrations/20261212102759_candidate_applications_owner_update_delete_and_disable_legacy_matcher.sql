-- Allow each signed-in candidate to update and delete only their own CV application rows.
-- This is required by the duplicate-CV update path and the account data deletion flow.

drop policy if exists "Candidates update own applications" on public.candidate_applications;
create policy "Candidates update own applications"
on public.candidate_applications
for update
to authenticated
using ((select auth.uid()) = user_id)
with check ((select auth.uid()) = user_id);

drop policy if exists "Candidates delete own applications" on public.candidate_applications;
create policy "Candidates delete own applications"
on public.candidate_applications
for delete
to authenticated
using ((select auth.uid()) = user_id);

-- The application-aware matcher is the supported multi-CV workflow.
-- Retire the older profile-only matcher, which generated alerts without an application_id.
do $$
declare
  old_job_id bigint;
begin
  select jobid into old_job_id
  from cron.job
  where jobname = 'match-cv-jobs-every-30-minutes'
  limit 1;

  if old_job_id is not null then
    perform cron.unschedule(old_job_id);
  end if;
end
$$;
