const MODEL = "@cf/google/gemma-4-26b-a4b-it";
const RATE_WINDOW_MS = 10 * 60 * 1000;
const RATE_LIMIT = 8;
const rateBuckets = new Map();

function jsonResponse(data, status, request) {
  const headers = {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store, max-age=0",
    "x-content-type-options": "nosniff",
    "referrer-policy": "same-origin"
  };
  const origin = request && request.headers.get("Origin");
  if (origin && request && origin === new URL(request.url).origin) {
    headers["access-control-allow-origin"] = origin;
    headers.vary = "Origin";
  }
  return new Response(JSON.stringify(data), { status, headers });
}

function cleanText(value, maxLength) {
  return String(value || "").replace(/\s+/g, " ").trim().slice(0, maxLength);
}

function dhakaToday() {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Dhaka",
    year: "numeric",
    month: "2-digit",
    day: "2-digit"
  }).formatToParts(new Date());
  const values = {};
  for (const part of parts) {
    if (part.type !== "literal") values[part.type] = part.value;
  }
  return values.year + "-" + values.month + "-" + values.day;
}

function safeHttpsUrl(value) {
  try {
    const url = new URL(String(value || ""));
    if (url.protocol !== "https:" || url.username || url.password) return null;
    return url.href;
  } catch {
    return null;
  }
}

function applyRateLimit(request) {
  const ip = request.headers.get("CF-Connecting-IP") || "unknown";
  const now = Date.now();
  let bucket = rateBuckets.get(ip);
  if (!bucket || now - bucket.startedAt >= RATE_WINDOW_MS) {
    bucket = { startedAt: now, count: 0 };
  }
  bucket.count += 1;
  rateBuckets.set(ip, bucket);

  if (rateBuckets.size > 1500) {
    for (const [key, value] of rateBuckets) {
      if (now - value.startedAt >= RATE_WINDOW_MS) rateBuckets.delete(key);
    }
  }

  return bucket.count <= RATE_LIMIT;
}

async function findRelevantJobs(requestUrl, question) {
  try {
    const feedUrl = new URL("/jobs.json", requestUrl);
    const response = await fetch(feedUrl.toString(), {
      headers: { accept: "application/json" }
    });
    if (!response.ok) return [];
    const payload = await response.json();
    const jobs = Array.isArray(payload.jobs) ? payload.jobs : [];
    const today = dhakaToday();
    const activeJobs = jobs.filter((job) => {
      const deadline = cleanText(job.deadline, 10);
      return !deadline || deadline >= today;
    });

    const query = cleanText(question, 1200).toLocaleLowerCase();
    const queryWords = new Set(
      (query.match(/[\p{L}\p{N}]{2,}/gu) || []).filter((word) =>
        !["কী", "কি", "আর", "এবং", "জন্য", "থেকে", "আমার", "একটা", "করে", "হবে", "the", "and", "for", "with", "job", "jobs"].includes(word)
      )
    );
    const wantsGovernment = /সরকারি|government|govt/.test(query);
    const wantsPrivate = /বেসরকারি|প্রাইভেট|private|ngo/.test(query);

    const scored = activeJobs
      .filter((job) => {
        if (wantsGovernment && job.category !== "government") return false;
        if (wantsPrivate && job.category !== "private") return false;
        return true;
      })
      .map((job) => {
        const haystack = [
          job.title,
          job.title_en,
          job.organization,
          job.location,
          job.district,
          job.source_name
        ].join(" ").toLocaleLowerCase();
        let score = 0;
        for (const word of queryWords) {
          if (haystack.includes(word)) score += 1;
        }
        return { job, score };
      })
      .sort((a, b) => b.score - a.score);

    const matched = scored.filter((item) => item.score > 0);
    const selected = (matched.length ? matched : scored).slice(0, 6);
    return selected.map(({ job }) => ({
      id: cleanText(job.id, 100),
      title: cleanText(job.title, 180),
      organization: cleanText(job.organization, 160),
      category: job.category === "government" ? "সরকারি" : "বেসরকারি",
      location: cleanText(job.location || job.district || "", 100),
      deadline: cleanText(job.deadline, 10),
      sourceName: cleanText(job.source_name, 90),
      sourceUrl: safeHttpsUrl(job.official_notice_page) || safeHttpsUrl(job.source_url)
    }));
  } catch {
    return [];
  }
}

export async function onRequestGet({ env }) {
  const ready = Boolean(env && env.AI && typeof env.AI.run === "function");
  return new Response(JSON.stringify({
    status: ready ? "ready" : "not_configured",
    model: MODEL,
    message: ready
      ? "Workers AI binding is available."
      : "Add a Workers AI binding named AI to this Pages project and redeploy."
  }), {
    status: ready ? 200 : 503,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store, max-age=0",
      "x-content-type-options": "nosniff"
    }
  });
}

export async function onRequestOptions({ request }) {
  const origin = request.headers.get("Origin");
  if (origin && origin !== new URL(request.url).origin) {
    return jsonResponse({ error: "Origin not allowed." }, 403, request);
  }
  return new Response(null, {
    status: 204,
    headers: {
      "allow": "POST, OPTIONS",
      "access-control-allow-methods": "POST, OPTIONS",
      "access-control-allow-headers": "Content-Type",
      "cache-control": "no-store"
    }
  });
}

export async function onRequestPost({ request, env }) {
  const origin = request.headers.get("Origin");
  if (origin && origin !== new URL(request.url).origin) {
    return jsonResponse({ error: "এই ঠিকানা থেকে অনুরোধ গ্রহণ করা হচ্ছে না।" }, 403, request);
  }

  if (!request.headers.get("content-type")?.toLowerCase().includes("application/json")) {
    return jsonResponse({ error: "JSON অনুরোধ পাঠান।" }, 415, request);
  }

  const contentLength = Number(request.headers.get("content-length") || 0);
  if (contentLength > 14000) {
    return jsonResponse({ error: "বার্তাটি অনেক বড়। ছোট করে লিখুন।" }, 413, request);
  }

  let body;
  try {
    body = await request.json();
  } catch {
    return jsonResponse({ error: "বার্তাটি পড়া যায়নি। আবার চেষ্টা করুন।" }, 400, request);
  }

  const messages = Array.isArray(body.messages) ? body.messages.slice(-8) : [];
  if (!messages.length) {
    return jsonResponse({ error: "আপনার প্রশ্নটি লিখুন।" }, 400, request);
  }

  const safeMessages = [];
  let totalLength = 0;
  for (const item of messages) {
    if (!item || !["user", "assistant"].includes(item.role)) continue;
    const content = cleanText(item.content, 1200);
    if (!content) continue;
    totalLength += content.length;
    safeMessages.push({ role: item.role, content });
  }

  if (
    !safeMessages.length ||
    safeMessages[safeMessages.length - 1].role !== "user" ||
    totalLength > 4800
  ) {
    return jsonResponse({ error: "প্রশ্ন বা কথোপকথনটি ছোট করে আবার পাঠান।" }, 400, request);
  }

  if (!applyRateLimit(request)) {
    return jsonResponse({
      error: "অনেক দ্রুত প্রশ্ন পাঠানো হয়েছে। কয়েক মিনিট পর আবার চেষ্টা করুন।"
    }, 429, request);
  }

  if (!env || !env.AI || typeof env.AI.run !== "function") {
    return jsonResponse({
      error: "AI সংযোগ এখনো চালু হয়নি। Cloudflare Pages-এ AI নামে Workers AI binding যোগ করে সাইট redeploy করতে হবে।",
      code: "AI_BINDING_NOT_CONFIGURED"
    }, 503, request);
  }

  const latestQuestion = safeMessages[safeMessages.length - 1].content;
  const relevantJobs = await findRelevantJobs(request.url, latestQuestion);
  const jobContext = relevantJobs.length
    ? "সাইটের jobs.json থেকে পাওয়া বর্তমান, মেয়াদ না-পেরোনো বিজ্ঞপ্তির তথ্য নিচে দেওয়া হলো। এগুলো ছাড়া অন্য কোনো চলমান বিজ্ঞপ্তি আছে বলে দাবি করবে না:\n" +
      relevantJobs.map((job, index) =>
        (index + 1) + ". পদ: " + job.title +
        "; প্রতিষ্ঠান: " + job.organization +
        "; ধরন: " + job.category +
        "; কর্মস্থল: " + (job.location || "প্রকাশিত নয়") +
        "; শেষ তারিখ: " + (job.deadline || "প্রকাশিত নয়") +
        "; উৎস: " + job.sourceName +
        "; অফিসিয়াল লিংক: " + (job.sourceUrl || "সাইটের বিজ্ঞপ্তি থেকে যাচাই করুন")
      ).join("\n")
    : "এই মুহূর্তে jobs.json থেকে প্রাসঙ্গিক সক্রিয় বিজ্ঞপ্তি পাওয়া যায়নি। কোনো চাকরি বা শেষ তারিখ বানিয়ে বলবে না।";

  const systemPrompt =
    "তুমি 'চাকরির খবর' ওয়েবসাইটের বাংলা-প্রথম চাকরি ও ক্যারিয়ার সহকারী। " +
    "সহজ, পরিষ্কার বাংলায় উত্তর দেবে; ব্যবহারকারী ইংরেজিতে লিখলে ইংরেজিতেও উত্তর দিতে পারো। " +
    "তোমার কাজ বাংলাদেশের সরকারি ও বেসরকারি চাকরি, আবেদন প্রক্রিয়া, CV, সাক্ষাৎকার, দক্ষতা উন্নয়ন ও ওয়েবসাইট ব্যবহারে সাহায্য করা। " +
    "চাকরির তথ্যের ক্ষেত্রে নিচে দেওয়া jobs.json তথ্যকে বর্তমান তালিকা হিসেবে ব্যবহার করবে। কোনো পদ, বেতন, যোগ্যতা, শেষ তারিখ, নিয়োগদাতা বা আবেদন-লিংক অনুমান করে বানাবে না। " +
    "অপ্রকাশিত তথ্য হলে স্পষ্ট করে বলবে যে মূল নিয়োগ বিজ্ঞপ্তিতে যাচাই করতে হবে। অফিসিয়াল লিংক দিলে সেটি অপরিবর্তিত রাখবে। " +
    "চাকরির খবর সরকারি নিয়োগকারী সংস্থা নয়; আবেদন করার আগে নিয়োগদাতার অফিসিয়াল বিজ্ঞপ্তি যাচাই করতে বলবে। " +
    "কখনো ব্যবহারকারীর পাসওয়ার্ড, OTP, জাতীয় পরিচয়পত্র নম্বর বা ব্যক্তিগত CV এখানে পাঠাতে বলবে না। " +
    "তুমি ব্যবহারকারীর হয়ে আবেদন জমা, টাকা প্রদান বা চাকরি নিশ্চিত করতে পারো না। উত্তর সংক্ষিপ্ত ও কার্যকর রাখবে।\n\n" +
    "বাংলাদেশ সময় অনুযায়ী আজকের তারিখ: " + dhakaToday() + ".\n\n" +
    "প্রাসঙ্গিক চাকরির তথ্য:\n" + jobContext;

  try {
    const result = await env.AI.run(MODEL, {
      messages: [{ role: "system", content: systemPrompt }, ...safeMessages],
      max_completion_tokens: 700,
      temperature: 0.25
    });
    const answer = result?.choices?.[0]?.message?.content ??
      result?.response ??
      result?.result?.response;
    if (typeof answer !== "string" || !answer.trim()) {
      throw new Error("The model returned an empty response.");
    }

    return jsonResponse({
      answer: answer.trim().slice(0, 7000),
      model: MODEL,
      sources: relevantJobs
        .filter((job) => job.sourceUrl)
        .slice(0, 4)
        .map((job) => ({
          title: job.title,
          organization: job.organization,
          url: job.sourceUrl
        }))
    }, 200, request);
  } catch (error) {
    const message = String(error && error.message || "");
    const status = /429|quota|neuron|rate limit/i.test(message) ? 429 : 503;
    return jsonResponse({
      error: status === 429
        ? "আজকের বিনামূল্যের AI ব্যবহারের সীমা শেষ হয়েছে বা সার্ভার ব্যস্ত। পরে আবার চেষ্টা করুন।"
        : "AI সহকারী এখন উত্তর দিতে পারছে না। কিছুক্ষণ পরে আবার চেষ্টা করুন।",
      code: "AI_TEMPORARILY_UNAVAILABLE"
    }, status, request);
  }
}
