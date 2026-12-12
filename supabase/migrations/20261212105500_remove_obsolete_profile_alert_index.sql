-- The scheduled matcher now reads candidate_applications directly.
-- Push delivery looks up profiles by their primary key, so this legacy
-- alerts_enabled-only index is no longer used.
drop index if exists public.candidate_profiles_alerts_idx;
