-- Delete one CV application atomically and clear the mirrored profile copy.
create or replace function public.delete_candidate_application(p_application_id uuid)
returns text
language plpgsql
security definer
set search_path = ''
as $function$
declare
  v_user_id uuid := auth.uid();
  v_app public.candidate_applications%rowtype;
begin
  if v_user_id is null then
    raise exception 'Authentication required.';
  end if;
  select * into v_app
  from public.candidate_applications
  where id = p_application_id and user_id = v_user_id
  for update;
  if not found then
    raise exception 'CV application not found.';
  end if;
  update public.candidate_profiles
  set full_name=null, phone=null, cv_path=null, cv_file_name=null,
      cv_mime_type=null, cv_uploaded_at=null, cv_text=null,
      skills='{}'::text[], education_level=null, experience_years=null,
      preferred_job_types='{}'::text[], preferred_divisions='{}'::text[],
      preferred_keywords='{}'::text[], minimum_salary_bdt=null,
      consent_at=null, updated_at=now()
  where user_id=v_user_id
    and (
      (v_app.cv_path is not null and cv_path=v_app.cv_path)
      or (v_app.cv_path is null and cv_path is null
        and cv_file_name is not distinct from v_app.cv_file_name
        and full_name is not distinct from v_app.full_name
        and coalesce(cv_text,'')=coalesce(v_app.cv_text,''))
    );
  delete from public.candidate_applications
  where id=p_application_id and user_id=v_user_id;
  return v_app.cv_path;
end
$function$;
revoke all on function public.delete_candidate_application(uuid) from public, anon, authenticated;
grant execute on function public.delete_candidate_application(uuid) to authenticated;

-- Delete all candidate account data transactionally; file paths are returned
-- so the browser can remove objects from the private Storage bucket afterwards.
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
  delete from public.push_subscriptions where user_id=v_user_id;
  delete from public.candidate_profiles where user_id=v_user_id;
  return coalesce(v_paths, '{}'::text[]);
end
$function$;
revoke all on function public.delete_my_candidate_data() from public, anon, authenticated;
grant execute on function public.delete_my_candidate_data() to authenticated;
