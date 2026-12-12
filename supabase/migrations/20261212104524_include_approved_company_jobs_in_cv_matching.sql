-- Keep the per-CV matcher as the single scheduled source of matches and alerts.
-- Approved employer-submitted jobs are merged into the official feed before CV scoring.
CREATE OR REPLACE FUNCTION public.match_all_application_cvs()
 RETURNS integer
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  response extensions.http_response;
  feed jsonb;
  company_feed jsonb;
  app record;
  job jsonb;
  jid text;
  txt text;
  title_txt text;
  term text;
  skill_hits integer;
  role_hit boolean;
  location_hit boolean;
  education_hit boolean;
  score integer;
  reasons text[];
  n integer := 0;
  cvtxt text;
  skill_aliases text[];
  role_aliases text[];
  alias text;
begin
  select * into response from extensions.http_get('https://chakrir-khobor.pages.dev/jobs.json');
  if response.status <> 200 then
    raise exception 'Job feed request failed: %', response.status;
  end if;
  feed := response.content::jsonb;

  -- Merge approved employer-submitted jobs into the same per-CV matcher.
  -- Use the employer's application link as the first-choice action URL.
  select coalesce(
    jsonb_agg(
      jsonb_build_object(
        'id', 'company-' || s.id::text,
        'title', s.job_title,
        'organization', s.company_name,
        'category', s.category,
        'division', nullif(s.division, 'all'),
        'district', s.district,
        'location', concat_ws(', ', s.workplace, s.district),
        'workplace', s.workplace,
        'vacancy', s.vacancy,
        'salary', s.salary,
        'education', s.education,
        'experience', s.experience,
        'description', s.description,
        'deadline', case when s.deadline is null then null else to_char(s.deadline, 'YYYY-MM-DD') end,
        'source_url', coalesce(s.application_url, s.source_url)
      )
    ),
    '[]'::jsonb
  )
  into company_feed
  from public.company_job_submissions s
  where s.status = 'approved'
    and (s.deadline is null or s.deadline >= current_date);

  feed := jsonb_set(
    feed,
    '{jobs}',
    coalesce(feed->'jobs', '[]'::jsonb) || company_feed,
    true
  );

  for app in select * from public.candidate_applications loop
    cvtxt := lower(coalesce(app.cv_text, ''));
    for job in select value from jsonb_array_elements(coalesce(feed->'jobs', '[]'::jsonb)) loop
      jid := coalesce(nullif(job->>'id',''), nullif(job->>'job_code',''), nullif(job->>'source_url',''));
      if jid is null or nullif(job->>'title','') is null then continue; end if;

      title_txt := lower(coalesce(job->>'title',''));
      txt := lower(concat_ws(' ', job->>'title', job->>'description', job->>'category',
        job->>'organization', job->>'division', job->>'location', job->>'district',
        job->>'education', job->>'experience'));

      -- Add bilingual title synonyms so Bangla and English CVs can match the same role.
      if title_txt like '%স্বাস্থ্য কর্মী%' or title_txt like '%স্বাস্থ্যকর্মী%' then
        txt := txt || ' health worker community health health awareness community outreach first aid';
      elsif title_txt like '%সিস্টেম ইঞ্জিনিয়ার%' or title_txt like '%system engineer%' or title_txt like '%hardware support%' then
        txt := txt || ' it support assistant technical support computer hardware troubleshooting';
      elsif title_txt like '%কাস্টমার%' or title_txt like '%customer experience%' then
        txt := txt || ' customer service customer support customer experience';
      elsif title_txt like '%বিক্রয়%' or title_txt like '%বিক্রয়%' or title_txt like '%sales%' then
        txt := txt || ' sales sales representative sales associate';
      elsif title_txt like '%ডাটা এন্ট্রি%' or title_txt like '%data entry%' then
        txt := txt || ' data entry operator data entry';
      elsif title_txt like '%কম্পিউটার অপারেটর%' or title_txt like '%computer operator%' then
        txt := txt || ' computer operator computer operations';
      end if;

      score := 0;
      reasons := array[]::text[];
      skill_hits := 0;
      role_hit := false;
      location_hit := false;
      education_hit := false;

      -- Explicit user-entered skills.
      foreach term in array coalesce(app.skills, '{}'::text[]) loop
        term := lower(trim(term));
        if length(term) >= 3 and position(term in txt) > 0 then
          skill_hits := skill_hits + 1;
          reasons := array_append(reasons, 'দক্ষতা: ' || term);
        end if;
      end loop;

      -- Skills extracted from CV text, including health/community work terms.
      skill_aliases := array[
        'community health','health awareness','community outreach','first aid',
        'computer hardware','hardware troubleshooting','software installation',
        'networking','printer setup','customer service','customer support',
        'data entry','record keeping','ms word','ms excel','sales','driving',
        'cleaning','inventory management','accounting','typing','communication',
        'teamwork','time management','office administration','it support'
      ];
      foreach alias in array skill_aliases loop
        if position(alias in cvtxt) > 0 and position(alias in txt) > 0
           and not exists(select 1 from unnest(coalesce(app.skills, '{}'::text[])) s where lower(trim(s)) = alias) then
          skill_hits := skill_hits + 1;
          reasons := array_append(reasons, 'CV-তে থাকা দক্ষতা: ' || alias);
        end if;
      end loop;
      score := score + least(50, skill_hits * 10);

      -- Role matching uses the user's preferred roles and recognized bilingual role equivalents.
      foreach term in array coalesce(app.preferred_keywords, '{}'::text[]) loop
        term := lower(trim(term));
        if length(term) >= 3 and position(term in txt) > 0 then
          role_hit := true;
          reasons := array_append(reasons, 'পছন্দের পদ: ' || term);
        end if;
      end loop;
      if not role_hit and (
        (cvtxt like '%health worker%' or cvtxt like '%স্বাস্থ্য কর্মী%') and
          (title_txt like '%স্বাস্থ্য কর্মী%' or title_txt like '%স্বাস্থ্যকর্মী%' or txt like '%health worker%')
        or (cvtxt like '%it support%' or cvtxt like '%computer operator%') and
          (txt like '%it support%' or txt like '%computer operator%' or txt like '%hardware support%')
        or (cvtxt like '%customer service%' or cvtxt like '%customer experience%') and
          (txt like '%customer service%' or txt like '%customer experience%')
        or cvtxt like '%sales%' and txt like '%sales%'
        or cvtxt like '%data entry%' and txt like '%data entry%'
      ) then
        role_hit := true;
        reasons := array_append(reasons, 'পদের ধরন: CV-এর সঙ্গে সামঞ্জস্যপূর্ণ');
      end if;
      if role_hit then score := score + 30; end if;

      if coalesce(array_length(app.preferred_divisions,1),0) > 0 and exists(
        select 1 from unnest(app.preferred_divisions) d
        where lower(d) = lower(coalesce(job->>'division',''))
           or position(lower(d) in lower(concat_ws(' ', job->>'location', job->>'district'))) > 0
      ) then
        location_hit := true;
        score := score + 10;
        reasons := array_append(reasons, 'পছন্দের বিভাগ/অবস্থান');
      end if;

      if app.education_level is not null and nullif(job->>'education','') is not null
         and position(lower(app.education_level) in lower(job->>'education')) > 0 then
        education_hit := true;
        score := score + 10;
        reasons := array_append(reasons, 'শিক্ষাগত যোগ্যতা');
      end if;

      score := least(score, 100);

      insert into public.candidate_cv_matches(
        application_id,user_id,job_id,job_title,organization,source_url,deadline,
        match_score,matched_reasons,is_match,checked_at
      )
      values(
        app.id,app.user_id,jid,left(job->>'title',240),
        nullif(left(job->>'organization',160),''),
        case when coalesce(job->>'source_url','') like 'https://%' then job->>'source_url' end,
        case when coalesce(job->>'deadline','') ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' then (job->>'deadline')::date end,
        score,reasons,score >= 35,now()
      )
      on conflict(application_id,job_id) do update set
        job_title=excluded.job_title,organization=excluded.organization,
        source_url=excluded.source_url,deadline=excluded.deadline,
        match_score=excluded.match_score,matched_reasons=excluded.matched_reasons,
        is_match=excluded.is_match,checked_at=now();

      if score >= 35 then
        insert into public.job_alerts(
          user_id,application_id,cv_file_name,job_id,job_title,organization,
          source_url,deadline,match_score,matched_reasons,delivery_status
        )
        values(
          app.user_id,app.id,app.cv_file_name,jid,left(job->>'title',240),
          nullif(left(job->>'organization',160),''),
          case when coalesce(job->>'source_url','') like 'https://%' then job->>'source_url' end,
          case when coalesce(job->>'deadline','') ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' then (job->>'deadline')::date end,
          score,reasons,'pending'
        )
        on conflict(user_id,application_id,job_id) where application_id is not null
        do update set
          cv_file_name=excluded.cv_file_name,job_title=excluded.job_title,
          organization=excluded.organization,source_url=excluded.source_url,
          deadline=excluded.deadline,match_score=excluded.match_score,
          matched_reasons=excluded.matched_reasons;
      else
        delete from public.job_alerts
        where user_id=app.user_id and application_id=app.id and job_id=jid;
      end if;
      n := n + 1;
    end loop;
  end loop;
  return n;
end
$function$

