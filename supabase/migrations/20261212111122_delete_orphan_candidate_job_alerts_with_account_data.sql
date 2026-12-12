-- Also remove any legacy alerts that are not linked to a CV application.
-- Application-linked alerts already cascade; this covers older nullable application_id rows.
create or replace function public.delete_my_candidate_data()
returns text[]
language plpgsql
security definer
set search_path = ''
as $function$
declare
  v_user_id uuid := auth.uid();
  v_paths text[];
begin
  if v_user_id is null then
    raise exception 'Authentication required.';
  end if;
  select coalesce(array_agg(distinct x.cv_path) filter (where x.cv_path is not null), '{}'::text[])
  into v_paths
  from (
    select cv_path from public.candidate_applications where user_id=v_user_id
    union all
    select cv_path from public.candidate_profiles where user_id=v_user_id
  ) x;
  delete from public.candidate_applications where user_id=v_user_id;
  delete from public.job_alerts where user_id=v_user_id;
  delete from public.push_subscriptions where user_id=v_user_id;
  delete from public.candidate_profiles where user_id=v_user_id;
  return coalesce(v_paths, '{}'::text[]);
end
$function$;
revoke all on function public.delete_my_candidate_data() from public, anon, authenticated;
grant execute on function public.delete_my_candidate_data() to authenticated;
