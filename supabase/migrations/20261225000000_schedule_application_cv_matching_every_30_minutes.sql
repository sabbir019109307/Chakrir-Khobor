-- Restore the application-aware CV matcher on the requested 30-minute schedule.
-- The previous migration retired the legacy profile-only job; this schedules the
-- current multi-CV matcher, which respects consent_at and writes per-application matches.

do $$
declare
  existing_job_id bigint;
begin
  select jobid into existing_job_id
  from cron.job
  where jobname = 'match-application-cvs-every-30-minutes'
  limit 1;

  if existing_job_id is not null then
    perform cron.unschedule(existing_job_id);
  end if;

  perform cron.schedule(
    'match-application-cvs-every-30-minutes',
    '*/30 * * * *',
    'select public.match_all_application_cvs();'
  );
end
$$;
