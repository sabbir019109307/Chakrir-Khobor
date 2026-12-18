import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "npm:@supabase/supabase-js@2.95.0";

const APP_ORIGIN = "https://chakrir-khobor.pages.dev";
const corsHeaders = {
  "Access-Control-Allow-Origin": APP_ORIGIN,
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
  "Vary": "Origin",
};

function json(data: Record<string, unknown>, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { ...corsHeaders, "Content-Type": "application/json; charset=utf-8" },
  });
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: corsHeaders });
  if (req.method !== "POST") return json({ error: "Method not allowed." }, 405);

  const origin = req.headers.get("origin");
  if (origin && origin !== APP_ORIGIN) return json({ error: "Origin not allowed." }, 403);

  const authorization = req.headers.get("authorization") ?? "";
  const token = authorization.replace(/^Bearer\s+/i, "").trim();
  if (!token || token === authorization) return json({ error: "Sign in is required." }, 401);

  const supabaseUrl = Deno.env.get("SUPABASE_URL");
  const serviceKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!supabaseUrl || !serviceKey) return json({ error: "Admin service is not configured." }, 503);

  const admin = createClient(supabaseUrl, serviceKey, {
    auth: { persistSession: false, autoRefreshToken: false },
  });

  const { data: authData, error: authError } = await admin.auth.getUser(token);
  const user = authData?.user;
  if (authError || !user) return json({ error: "Your session is invalid. Please sign in again." }, 401);
  if (user.app_metadata?.site_admin !== true) return json({ error: "You are not authorised to view website reports." }, 403);

  let payload: Record<string, unknown>;
  try {
    const raw = await req.text();
    if (raw.length > 4000) return json({ error: "Request is too large." }, 413);
    payload = JSON.parse(raw);
  } catch {
    return json({ error: "Invalid request body." }, 400);
  }

  const action = typeof payload.action === "string" ? payload.action : "";
  if (action === "list") {
    const requestedStatus = typeof payload.status === "string" ? payload.status : "";
    const allowedStatuses = new Set(["pending", "reviewing", "resolved", "dismissed"]);
    const offset = Number.isInteger(payload.offset) ? Math.max(0, Math.min(10000, Number(payload.offset))) : 0;

    let query = admin
      .from("website_reports")
      .select("id,report_type,page_url,job_reference,reporter_email,details,status,created_at", { count: "exact" })
      .order("created_at", { ascending: false })
      .range(offset, offset + 49);

    if (requestedStatus && allowedStatuses.has(requestedStatus)) query = query.eq("status", requestedStatus);
    else if (requestedStatus && requestedStatus !== "all") return json({ error: "Invalid status filter." }, 400);

    const { data, error, count } = await query;
    if (error) {
      console.error("Admin report listing failed:", error.message);
      return json({ error: "Reports could not be loaded." }, 500);
    }
    return json({ reports: data ?? [], count: count ?? 0, offset, limit: 50 });
  }

  if (action === "update") {
    const id = typeof payload.id === "string" ? payload.id : "";
    const status = typeof payload.status === "string" ? payload.status : "";
    if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(id)) {
      return json({ error: "Invalid report identifier." }, 400);
    }
    if (!new Set(["pending", "reviewing", "resolved", "dismissed"]).has(status)) {
      return json({ error: "Invalid report status." }, 400);
    }
    const { data, error } = await admin
      .from("website_reports")
      .update({ status })
      .eq("id", id)
      .select("id,status")
      .maybeSingle();
    if (error) {
      console.error("Admin report update failed:", error.message);
      return json({ error: "Report status could not be updated." }, 500);
    }
    if (!data) return json({ error: "Report not found." }, 404);
    return json({ ok: true, report: data });
  }

  return json({ error: "Unsupported action." }, 400);
});
