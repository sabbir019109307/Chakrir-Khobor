-- User-facing website issue reports; direct table access stays private.
create table if not exists public.website_reports (
  id uuid primary key default gen_random_uuid(),
  report_type text not null check (report_type in ('incorrect_job','broken_link','filter_issue','account_cv','other')),
  page_url text not null check (page_url ~ '^https://chakrir-khobor[.]pages[.]dev(/|[?]|$)'),
  job_reference text check (job_reference is null or char_length(job_reference) <= 220),
  reporter_email text check (reporter_email is null or reporter_email ~* '^[A-Z0-9._%+-]+@[A-Z0-9.-]+[.][A-Z]{2,}$'),
  details text not null check (char_length(details) between 20 and 3000),
  ip_hash text not null check (ip_hash ~ '^[a-f0-9]{64}$'),
  status text not null default 'pending' check (status in ('pending','reviewing','resolved','dismissed')),
  created_at timestamptz not null default now()
);
create index if not exists website_reports_rate_limit_idx on public.website_reports (ip_hash, created_at desc);
create index if not exists website_reports_pending_idx on public.website_reports (created_at desc) where status = 'pending';
alter table public.website_reports enable row level security;
revoke all on table public.website_reports from public, anon, authenticated;
grant all on table public.website_reports to service_role;
