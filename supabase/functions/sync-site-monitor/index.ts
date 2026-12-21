import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import * as jose from "jsr:@panva/jose@6";
import { createClient } from "npm:@supabase/supabase-js@2.95.0";
import webpush from "npm:web-push@3.6.7";

const REPOSITORY = "sabbir019109307/Chakrir-Khobor";
const REPOSITORY_ID = "1486677096";
const EXPECTED_WORKFLOW_REF = REPOSITORY + "/.github/workflows/daily-website-monitor.yml@refs/heads/main";
const MAX_MONITOR_PAGES = 250;
const OIDC_AUDIENCE = "chakrir-khobor-monitor";
const GITHUB_ISSUER = "https://token.actions.githubusercontent.com";
const GITHUB_JWKS = jose.createRemoteJWKSet(
  new URL("https://token.actions.githubusercontent.com/.well-known/jwks"),
);

function json(data: Record<string, unknown>, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8" },
  });
}

async function verifyGitHubActionsToken(token: string) {
  const { payload } = await jose.jwtVerify(token, GITHUB_JWKS, {
    issuer: GITHUB_ISSUER,
    audience: OIDC_AUDIENCE,
    algorithms: ["RS256"],
  });
  if (payload.repository !== REPOSITORY || String(payload.repository_id) !== REPOSITORY_ID) {
    throw new Error("Repository identity is not allowed.");
  }
  if (payload.ref !== "refs/heads/main" || payload.workflow_ref !== EXPECTED_WORKFLOW_REF) {
    throw new Error("Workflow or branch identity is not allowed.");
  }
  if (payload.event_name !== "schedule" && payload.event_name !== "workflow_dispatch" && payload.event_name !== "push") {
    throw new Error("This workflow event is not allowed.");
  }
  return payload;
}

Deno.serve(async (req: Request) => {
  if (req.method !== "POST") return json({ error: "Method not allowed." }, 405);
  const authorization = req.headers.get("authorization") ?? "";
  const match = authorization.match(/^Bearer\s+(.+)$/i);
  if (!match) return json({ error: "GitHub Actions identity token is required." }, 401);

  let identity: jose.JWTPayload;
  try {
    identity = await verifyGitHubActionsToken(match[1].trim());
  } catch (error) {
    console.warn("Site monitor OIDC verification failed:", String(error));
    return json({ error: "GitHub Actions identity could not be verified." }, 401);
  }

  let report: Record<string, unknown>;
  try {
    const raw = await req.text();
    if (raw.length > 100000) return json({ error: "Monitor report is too large." }, 413);
    report = JSON.parse(raw);
  } catch {
    return json({ error: "Invalid monitor report JSON." }, 400);
  }

  const runId = Number(report.run_id);
  const runNumber = Number(report.run_number);
  const status = typeof report.status === "string" ? report.status : "";
  const pages = Array.isArray(report.pages) ? report.pages : null;
  const issues = Array.isArray(report.issues) ? report.issues : null;
  const checkedAt = typeof report.checked_at === "string" ? new Date(report.checked_at) : null;
  if (!Number.isSafeInteger(runId) || runId <= 0 ||
      !Number.isSafeInteger(runNumber) || runNumber <= 0 ||
      (identity.run_id && Number(identity.run_id) !== runId) ||
      !["ok", "needs_attention", "error"].includes(status) ||
      !pages || pages.length > MAX_MONITOR_PAGES || !issues || issues.length > 200 ||
      !checkedAt || Number.isNaN(checkedAt.getTime())) {
    return json({ error: "Monitor report fields did not pass validation." }, 400);
  }

  const supabaseUrl = Deno.env.get("SUPABASE_URL");
  const serviceKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!supabaseUrl || !serviceKey) return json({ error: "Admin database service is not configured." }, 503);
  const admin = createClient(supabaseUrl, serviceKey, {
    auth: { persistSession: false, autoRefreshToken: false },
  });

  const pageList = pages as unknown[];
  const issueList = issues as unknown[];
  const guidance: Record<string, { title: string; severity: string; impact: string; recommendation: string }> = {
    monitor_execution_failed: {
      title: "স্বয়ংক্রিয় পরীক্ষা চালানো যায়নি",
      severity: "critical",
      impact: "আজকের ওয়েবসাইটের অবস্থা নিশ্চিত করা যায়নি।",
      recommendation: "GitHub Actions-এর লগে Python/Playwright ইনস্টল বা চালানোর ধাপ পরীক্ষা করুন।",
    },
    monitor_step_failed: {
      title: "পরীক্ষার ধাপ ব্যর্থ হয়েছে",
      severity: "high",
      impact: "আজকের পরীক্ষার ফল সম্পূর্ণ নাও হতে পারে।",
      recommendation: "GitHub Actions রান লগ খুলে ব্যর্থ ধাপটি পরীক্ষা করুন।",
    },
    page_http_error: {
      title: "পেজ খোলা যাচ্ছে না",
      severity: "high",
      impact: "ব্যবহারকারী এই পেজে ঢুকতে বা তথ্য দেখতে বাধা পেতে পারেন।",
      recommendation: "পেজের ঠিকানা, সার্ভার এবং Cloudflare Pages ডিপ্লয়মেন্ট পরীক্ষা করুন।",
    },
    javascript_runtime_error: {
      title: "পেজের JavaScript-এ ত্রুটি",
      severity: "high",
      impact: "কিছু বাটন, ফর্ম বা পেজের অংশ কাজ নাও করতে পারে।",
      recommendation: "ব্রাউজার কনসোলের ত্রুটির লাইন দেখে সংশ্লিষ্ট JavaScript ঠিক করুন।",
    },
    mobile_horizontal_overflow: {
      title: "মোবাইল স্ক্রিনে আড়াআড়ি স্ক্রল তৈরি হয়েছে",
      severity: "high",
      impact: "কিছু লেখা বা বাটন স্ক্রিনের বাইরে চলে যেতে পারে।",
      recommendation: "মোবাইল CSS, grid/flex width এবং দীর্ঘ লিংকের wrapping ঠিক করুন।",
    },
    pwa_manifest_invalid: {
      title: "অ্যাপের Manifest ফাইল সঠিক নয়",
      severity: "low",
      impact: "অ্যাপ ইনস্টল বা হোম স্ক্রিনে সঠিকভাবে দেখাতে সমস্যা হতে পারে।",
      recommendation: "manifest.json-এর JSON, name, start_url, display এবং icons যাচাই করুন।",
    },
    pwa_icon_missing: {
      title: "অ্যাপের একটি আইকন পাওয়া যায়নি",
      severity: "medium",
      impact: "অ্যাপ ইনস্টল বা হোম স্ক্রিনে সঠিক আইকন দেখা নাও যেতে পারে।",
      recommendation: "manifest.json-এ দেওয়া আইকনের ঠিকানা, ফাইল এবং image content-type পরীক্ষা করুন।",
    },
    service_worker_unavailable: {
      title: "অ্যাপের Service Worker পাওয়া যায়নি",
      severity: "high",
      impact: "অফলাইন ক্যাশ ও পুশ নোটিফিকেশন কাজ নাও করতে পারে।",
      recommendation: "sw.js প্রকাশিত আছে কি না এবং push/click handler পরীক্ষা করুন।",
    },
    navigation_failed: {
      title: "পেজে সংযোগ করা যায়নি",
      severity: "critical",
      impact: "ব্যবহারকারী পেজটি খুলতে নাও পারেন।",
      recommendation: "নেটওয়ার্ক, DNS, SSL এবং পেজের ঠিকানা পরীক্ষা করুন।",
    },
    empty_page: {
      title: "পেজে কোনো মূল কনটেন্ট নেই",
      severity: "critical",
      impact: "ব্যবহারকারী খালি পেজ দেখতে পারেন।",
      recommendation: "পেজের HTML, ডেটা লোড এবং JavaScript ত্রুটি পরীক্ষা করুন।",
    },
    division_filter_failed: {
      title: "বিভাগভিত্তিক ফিল্টার কাজ করছে না",
      severity: "high",
      impact: "ব্যবহারকারী ভুল বা অন্য বিভাগের চাকরি দেখতে পারেন।",
      recommendation: "বিভাগ নির্বাচন, চাকরির ডেটা এবং ফিল্টার ফাংশন পরীক্ষা করুন।",
    },
    button_function_failed: {
      title: "একটি বাটন প্রত্যাশামতো কাজ করেনি",
      severity: "high",
      impact: "সংশ্লিষ্ট মেনু বা নিয়ন্ত্রণ ব্যবহার করা কঠিন হতে পারে।",
      recommendation: "বাটনের click handler এবং সংশ্লিষ্ট panel পরীক্ষা করুন।",
    },
    missing_title: {
      title: "পেজের শিরোনাম অনুপস্থিত",
      severity: "low",
      impact: "ব্রাউজার ট্যাব ও সার্চ ইঞ্জিনে পেজটি সঠিকভাবে চেনা কঠিন হতে পারে।",
      recommendation: "পেজের HTML-এ উপযুক্ত title যোগ করুন।",
    },
    sitemap_unavailable: {
      title: "সাইটম্যাপ পাওয়া যায়নি",
      severity: "low",
      impact: "সার্চ ইঞ্জিনে নতুন পেজ খুঁজে পেতে দেরি হতে পারে।",
      recommendation: "sitemap.xml এবং Cloudflare Pages-এর প্রকাশনা পরীক্ষা করুন।",
    },
  };
  const enrichedIssues = issueList.map((value) => {
    if (!value || typeof value !== "object" || Array.isArray(value)) return value;
    const issue = value as Record<string, unknown>;
    const known = guidance[String(issue.type ?? "")];
    if (!known) return issue;
    return {
      ...issue,
      title_bn: typeof issue.title_bn === "string" ? issue.title_bn : known.title,
      severity: typeof issue.severity === "string" ? issue.severity : known.severity,
      severity_bn: typeof issue.severity_bn === "string" ? issue.severity_bn :
        known.severity === "critical" ? "জরুরি" :
        known.severity === "high" ? "উচ্চ" :
        known.severity === "medium" ? "মাঝারি" : "কম",
      impact_bn: typeof issue.impact_bn === "string" ? issue.impact_bn : known.impact,
      recommendation_bn: typeof issue.recommendation_bn === "string" ? issue.recommendation_bn : known.recommendation,
    };
  });
  report.issues = enrichedIssues;
  let analysis = report.analysis_bn && typeof report.analysis_bn === "object"
    ? report.analysis_bn as Record<string, unknown>
    : null;
  if (!analysis && enrichedIssues.length) {
    const rank: Record<string, number> = { critical: 4, high: 3, medium: 2, low: 1 };
    const highest = enrichedIssues
      .filter((issue): issue is Record<string, unknown> => Boolean(issue && typeof issue === "object" && !Array.isArray(issue)))
      .sort((a, b) => (rank[String(b.severity)] ?? 0) - (rank[String(a.severity)] ?? 0))[0];
    analysis = highest ? {
      engine: "server-rules-v1",
      severity: String(highest.severity ?? "medium"),
      severity_bn: String(highest.severity_bn ?? "মাঝারি"),
      headline: enrichedIssues.length + "টি সমস্যা পাওয়া গেছে; সর্বোচ্চ গুরুত্ব: " + String(highest.severity_bn ?? "মাঝারি") + "।",
      impact: String(highest.impact_bn ?? "ওয়েবসাইটের কিছু অংশ ঠিকমতো কাজ নাও করতে পারে।"),
      next_step: String(highest.recommendation_bn ?? "রিপোর্টের বিস্তারিত দেখে সংশ্লিষ্ট অংশ পরীক্ষা করুন।"),
      urgent_count: enrichedIssues.filter((issue) => {
        if (!issue || typeof issue !== "object" || Array.isArray(issue)) return false;
        return ["critical", "high"].includes(String((issue as Record<string, unknown>).severity));
      }).length,
    } : null;
  }
  if (!analysis) {
    analysis = {
      engine: "server-rules-v1",
      severity: status === "ok" ? "low" : "medium",
      severity_bn: status === "ok" ? "কম" : "মাঝারি",
      headline: status === "ok"
        ? "দৈনিক পরীক্ষায় কোনো সমস্যা পাওয়া যায়নি।"
        : "দৈনিক পরীক্ষার রিপোর্ট তৈরি হয়েছে; বিস্তারিত যাচাই প্রয়োজন।",
      impact: status === "ok"
        ? "পরীক্ষিত পেজগুলোতে স্বয়ংক্রিয়ভাবে শনাক্ত করা সমস্যা পাওয়া যায়নি।"
        : "পরীক্ষার ফল পর্যালোচনা করে প্রয়োজনীয় ব্যবস্থা নিতে হবে।",
      next_step: status === "ok"
        ? "পরবর্তী নির্ধারিত পরীক্ষার রিপোর্ট পর্যবেক্ষণ করুন।"
        : "সমস্যার তালিকা ও GitHub Actions লগ দেখে সংশ্লিষ্ট অংশ পরীক্ষা করুন।",
      urgent_count: 0,
    };
  }
  if (analysis) report.analysis_bn = analysis;

  // Free mode: deterministic Bengali diagnostics; no external paid AI API calls.
  const aiStatus = "free_rules";
  if (analysis) {
    analysis.engine = "free-rules-v1";
    analysis.ai_status = aiStatus;
    analysis.ai_setup_bn = "বিনামূল্যের নিয়মভিত্তিক বিশ্লেষণ চালু আছে। কোনো পেইড API ব্যবহার করা হচ্ছে না।";
    report.analysis_bn = analysis;
  }
  const analysisHeadline = typeof analysis?.headline === "string" ? analysis.headline : "";
  const analysisNextStep = typeof analysis?.next_step === "string" ? analysis.next_step : "";
  const fallbackSummary = status === "ok"
    ? "পরীক্ষা সম্পন্ন: " + pageList.length + "টি পেজ দেখা হয়েছে, কোনো সমস্যা পাওয়া যায়নি।"
    : status === "error"
      ? "পরীক্ষা ব্যর্থ: " + issueList.length + "টি সমস্যা পাওয়া গেছে।"
      : "সতর্কতা: " + issueList.length + "টি সমস্যা পাওয়া গেছে; " + pageList.length + "টি পেজ পরীক্ষা হয়েছে।";
  const summary = analysisHeadline || fallbackSummary;
  const pushBody = [analysisHeadline || fallbackSummary, analysisNextStep]
    .filter(Boolean)
    .join(" ");

  const row = {
    run_id: runId,
    run_number: runNumber,
    checked_at: checkedAt.toISOString(),
    status,
    pages_checked: pageList.length,
    issues_count: issueList.length,
    summary,
    report,
    workflow_url: typeof report.run_url === "string" ? report.run_url : null,
    notification_status: "pending",
  };

  const { error: upsertError } = await admin
    .from("site_monitor_reports")
    .upsert(row, { onConflict: "run_id", ignoreDuplicates: true });
  if (upsertError) {
    console.error("Monitor report insert failed:", upsertError.message);
    return json({ error: "Daily report could not be saved." }, 500);
  }

  const { data: saved, error: savedError } = await admin
    .from("site_monitor_reports")
    .select("run_id,notification_status")
    .eq("run_id", runId)
    .maybeSingle();
  if (savedError || !saved) return json({ error: "Saved report could not be verified." }, 500);

  let notificationStatus = saved.notification_status;
  let pushSent = 0;
  let pushFailed = 0;
  let pushTargets = 0;

  if (notificationStatus === "pending" || notificationStatus === "failed") {
    const { data: users, error: usersError } = await admin.auth.admin.listUsers({ page: 1, perPage: 1000 });
    if (usersError) {
      console.error("Site-admin accounts could not be loaded:", usersError.message);
      notificationStatus = "failed";
    } else {
      const adminIds = (users?.users ?? [])
        .filter((user) => user.app_metadata?.site_admin === true)
        .map((user) => user.id);
      if (!adminIds.length) {
        notificationStatus = "no_subscription";
      } else {
        const { data: subscriptions, error: subscriptionError } = await admin
          .from("push_subscriptions")
          .select("id,user_id,subscription")
          .in("user_id", adminIds);
        if (subscriptionError) {
          console.error("Site-admin push subscriptions could not be loaded:", subscriptionError.message);
          notificationStatus = "failed";
        } else if (!subscriptions?.length) {
          notificationStatus = "no_subscription";
        } else {
          const { data: config, error: configError } = await admin.rpc("chakrir_get_push_config");
          if (configError || !config?.vapid_public_key || !config?.vapid_private_key) {
            console.error("VAPID notification credentials are not available.");
            notificationStatus = "failed";
          } else {
            webpush.setVapidDetails(
              "https://chakrir-khobor.pages.dev/",
              config.vapid_public_key,
              config.vapid_private_key,
            );
            const pushPayload = JSON.stringify({
              title: status === "ok" ? "চাকরির খবর: দৈনিক পরীক্ষা সম্পন্ন" : "চাকরির খবর: ওয়েবসাইটে সমস্যা",
              body: pushBody.slice(0, 240),
              url: "https://chakrir-khobor.pages.dev/site-admin.html",
              tag: "site-monitor-" + runId,
            });
            pushTargets = subscriptions.length;
            for (const subscription of subscriptions) {
              try {
                await webpush.sendNotification(subscription.subscription, pushPayload, { TTL: 86400 });
                pushSent++;
              } catch (error) {
                pushFailed++;
                const statusCode = (error as { statusCode?: number })?.statusCode;
                if (statusCode === 404 || statusCode === 410) {
                  await admin.from("push_subscriptions").delete().eq("id", subscription.id);
                }
              }
            }
            notificationStatus = pushSent > 0 ? "sent" : "failed";
          }
        }
      }
    }
    await admin.from("site_monitor_reports")
      .update({
        notification_status: notificationStatus,
        notification_sent_at: pushSent > 0 ? new Date().toISOString() : null,
      })
      .eq("run_id", runId);
  }

  return json({
    ok: true,
    run_id: runId,
    status,
    pages_checked: pageList.length,
    issues_count: issueList.length,
    notification_status: notificationStatus,
    push_targets: pushTargets,
    push_sent: pushSent,
    push_failed: pushFailed,
    report_saved: true,
    workflow: identity.workflow_ref,
  });
});
