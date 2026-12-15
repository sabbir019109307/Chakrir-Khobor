-- Employer dashboard and in-site applications for Chakrir Khobor.
create table if not exists public.employer_profiles (
  user_id uuid primary key references auth.users(id) on delete cascade,
  company_name text not null check (char_length(company_name) between 2 and 160),
  company_website text not null check (company_website ~ '^https://'),
  contact_name text not null,
  contact_phone text not null,
  verified boolean not null default false,
  created_at timestamptz not null default now()
);
alter table public.company_job_submissions add column if not exists employer_user_id uuid references auth.users(id) on delete set null;
create index if not exists company_job_submissions_employer_idx on public.company_job_submissions(employer_user_id, submitted_at desc);
create table if not exists public.employer_applications (
  id uuid primary key default gen_random_uuid(),
  job_submission_id uuid not null references public.company_job_submissions(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  full_name text not null check (char_length(full_name) between 2 and 120),
  email text not null,
  phone text,
  cv_url text check (cv_url is null or cv_url ~ '^https://'),
  message text check (message is null or char_length(message) <= 3000),
  application_status text not null default 'new' check (application_status in ('new','reviewing','shortlisted','rejected')),
  created_at timestamptz not null default now(),
  unique(job_submission_id,user_id)
);
create index if not exists employer_applications_job_idx on public.employer_applications(job_submission_id, created_at desc);
alter table public.employer_profiles enable row level security;
alter table public.employer_applications enable row level security;
drop policy if exists "Employers read own profile" on public.employer_profiles;
create policy "Employers read own profile" on public.employer_profiles for select to authenticated using ((select auth.uid()) = user_id);
drop policy if exists "Employers create own profile" on public.employer_profiles;
create policy "Employers create own profile" on public.employer_profiles for insert to authenticated with check ((select auth.uid()) = user_id);
drop policy if exists "Employers submit jobs for own profile" on public.company_job_submissions;
drop policy if exists "Employers read own submissions" on public.company_job_submissions;
drop policy if exists "Public can view approved company jobs" on public.company_job_submissions;
create policy "Public and employers read allowed company jobs" on public.company_job_submissions for select to anon, authenticated using (status = 'approved' or (select auth.uid()) = employer_user_id);
drop policy if exists "Candidates read own employer applications" on public.employer_applications;
drop policy if exists "Employers read applications for own jobs" on public.employer_applications;
create policy "Applicants and employers read permitted applications" on public.employer_applications for select to authenticated using ((select auth.uid()) = user_id or exists (select 1 from public.company_job_submissions j where j.id = job_submission_id and j.employer_user_id = (select auth.uid())));
drop policy if exists "Candidates submit own employer applications" on public.employer_applications;
create policy "Candidates submit own employer applications" on public.employer_applications for insert to authenticated with check ((select auth.uid()) = user_id and exists (select 1 from public.company_job_submissions j where j.id = job_submission_id and j.status = 'approved' and (j.deadline is null or j.deadline >= current_date)));
drop policy if exists "Employers update application status for own jobs" on public.employer_applications;
create policy "Employers update application status for own jobs" on public.employer_applications for update to authenticated using (exists (select 1 from public.company_job_submissions j where j.id = job_submission_id and j.employer_user_id = (select auth.uid()))) with check (exists (select 1 from public.company_job_submissions j where j.id = job_submission_id and j.employer_user_id = (select auth.uid())));
create or replace function public.guard_employer_records() returns trigger language plpgsql set search_path = '' as $$
begin
  if tg_table_name = 'company_job_submissions' then
    if new.employer_user_id is not null then
      if new.employer_user_id <> auth.uid() then raise exception 'Employer ownership cannot be changed'; end if;
      if not exists (select 1 from public.employer_profiles ep where ep.user_id = auth.uid()) then raise exception 'Create an employer profile before submitting jobs'; end if;
    end if;
  elsif tg_table_name = 'employer_applications' then
    if new.job_submission_id <> old.job_submission_id or new.user_id <> old.user_id or new.full_name <> old.full_name or new.email <> old.email or coalesce(new.phone,'') <> coalesce(old.phone,'') or coalesce(new.cv_url,'') <> coalesce(old.cv_url,'') or coalesce(new.message,'') <> coalesce(old.message,'') or new.created_at <> old.created_at then raise exception 'Only application status may be changed'; end if;
    if not exists (select 1 from public.company_job_submissions j where j.id = old.job_submission_id and j.employer_user_id = auth.uid()) then raise exception 'Not authorised to update this application'; end if;
  end if;
  return new;
end;
$$;
drop trigger if exists guard_employer_job_owner on public.company_job_submissions;
create trigger guard_employer_job_owner before insert on public.company_job_submissions for each row execute function public.guard_employer_records();
drop trigger if exists guard_employer_application_updates on public.employer_applications;
create trigger guard_employer_application_updates before update on public.employer_applications for each row execute function public.guard_employer_records();
