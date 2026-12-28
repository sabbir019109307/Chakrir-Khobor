#!/usr/bin/env python3
"""Generate factual, crawlable detail pages for collected vacancies.

JobPosting structured data is emitted only when an official, complete notice
and all Google-required facts (including date, location and an apply route)
are available.
"""
from __future__ import annotations

import html
import json
import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
FEED = ROOT / "jobs.json"
OUTPUT = ROOT / "jobs"
ARCHIVE_PATH = ROOT / "all-jobs.html"
SITE = "https://chakrir-khobor.pages.dev"


def slug_for(job: dict) -> str:
    raw = str(job.get("id") or job.get("job_code") or job.get("source_url") or "job").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", raw).strip("-") or "job"
    return slug[:140]


def safe_url(value: object) -> str | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        parsed = urlparse(raw)
    except ValueError:
        return None
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        return None
    return raw


def safe_teletalk_notice_pdf_url(value: object) -> str | None:
    """Return only official Teletalk government circular PDFs."""
    raw = str(value or "").strip()
    try:
        parsed = urlparse(raw)
    except ValueError:
        return None
    host = (parsed.hostname or "").lower().rstrip(".")
    path = parsed.path or ""
    official_host = (
        host == "alljobs.teletalk.com.bd"
        or (host.endswith(".teletalk.com.bd") and host != "teletalk.com.bd")
    )
    official_path = (
        path.startswith("/media/public/uploads/governments/jobs/")
        or path.startswith("/docs/")
    )
    if (
        parsed.scheme != "https"
        or not official_host
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
        or not official_path
        or not path.lower().endswith(".pdf")
    ):
        return None
    return raw


def safe_teletalk_notice_page_url(value: object) -> str | None:
    """Return only numeric notice pages on the official Alljobs host."""
    raw = str(value or "").strip()
    try:
        parsed = urlparse(raw)
    except ValueError:
        return None
    if (
        parsed.scheme != "https"
        or (parsed.hostname or "").lower().rstrip(".") != "alljobs.teletalk.com.bd"
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
        or re.fullmatch(r"/exam-notices/\d+/?", parsed.path or "") is None
    ):
        return None
    return raw


def esc(value: object) -> str:
    return html.escape(str(value or "").strip(), quote=True)



DETAIL_SECTION_FIELDS = (
    ("চাকরির বিবরণ", ("description", "job_description", "job_summary", "summary", "overview")),
    ("দায়িত্ব", ("responsibilities", "duties", "job_responsibilities")),
    ("যোগ্যতা", ("requirements", "qualification", "educational_qualification", "education")),
    ("অভিজ্ঞতা", ("experience", "required_experience")),
    ("বেতন ও সুবিধা", ("salary", "salary_range", "benefits", "compensation")),
    ("আবেদনের নিয়ম", ("how_to_apply", "application_instructions", "application_process")),
    ("চাকরির ধরন", ("employment_type", "job_type")),
)


def field_text(job: dict, keys: tuple[str, ...]) -> str:
    for key in keys:
        value = job.get(key)
        if isinstance(value, list):
            value = " · ".join(str(part).strip() for part in value if str(part).strip())
        elif isinstance(value, dict):
            value = " · ".join(f"{k}: {v}" for k, v in value.items() if str(v).strip())
        text = re.sub(r"\s+", " ", str(value or "")).strip()
        if text:
            return text[:8000]
    return ""


def has_substantive_details(job: dict) -> bool:
    """Index a detail page only when official sources provide substantial, specific content."""
    notice_text = field_text(job, ("official_notice_text",))
    if (
        job.get("official_notice_verified") is True
        and len(notice_text) >= 450
        and bool(str(job.get("official_notice_pdf_url") or "").strip())
    ):
        return True

    values = [field_text(job, keys) for _, keys in DETAIL_SECTION_FIELDS]
    meaningful = [value for value in values if len(value) >= 40]
    description = field_text(job, ("description", "job_description", "job_summary", "summary", "overview"))
    if len(description) >= 180:
        return True

    responsibilities = field_text(job, ("responsibilities", "duties", "job_responsibilities"))
    qualifications = field_text(job, ("requirements", "qualification", "educational_qualification", "education"))
    experience = field_text(job, ("experience", "required_experience"))
    if len(responsibilities) >= 120:
        return True
    if len(qualifications) >= 120 and len(experience) >= 80:
        return True
    return len(meaningful) >= 2 and sum(len(value) for value in meaningful) >= 700
def truncate_text(value: str, limit: int) -> str:
    value = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(value) <= limit:
        return value
    candidate = value[:limit - 1]
    boundary = candidate.rfind(" ")
    if boundary >= int(limit * 0.6):
        candidate = candidate[:boundary]
    return candidate.rstrip(" ,।:;-—") + "…"


def build_seo_title(title: str, organization: str) -> str:
    brand = " | চাকরির খবর"
    full = f"{title} — {organization}{brand}"
    if len(full) <= 60:
        return full
    with_brand = f"{title}{brand}"
    if len(with_brand) <= 60:
        return with_brand
    return truncate_text(title, 60)


def build_meta_description(job: dict, title: str, organization: str) -> str:
    parts = [title, organization]
    location = str(job.get("location") or job.get("district") or "").strip()
    deadline = str(job.get("deadline") or "").strip()
    vacancy = str(job.get("vacancy") or "").strip()
    if location:
        parts.append("কর্মস্থল: " + location)
    if deadline:
        parts.append("শেষ তারিখ: " + deadline)
    if vacancy:
        parts.append("পদসংখ্যা: " + vacancy)
    return truncate_text("। ".join(parts) + "। মূল বিজ্ঞপ্তি যাচাই করুন।", 155)


def render_detail_sections(job: dict) -> str:
    sections = []
    for label, keys in DETAIL_SECTION_FIELDS:
        value = field_text(job, keys)
        if not value:
            continue
        paragraphs = [
            f"<p>{esc(part)}</p>"
            for part in re.split(r"\n+", value)
            if part.strip()
        ]
        if paragraphs:
            sections.append(
                f'<section class="extra-section"><h2>{esc(label)}</h2>{"".join(paragraphs)}</section>'
            )
    return "\n".join(sections)


def render_official_notice_excerpt(job: dict) -> str:
    excerpt = str(job.get("official_notice_text") or "").strip()[:7000]
    pdf_url = safe_teletalk_notice_pdf_url(job.get("official_notice_pdf_url"))
    if not pdf_url:
        return ""
    pdf_link = (
        f'<p><a class="button secondary" href="{esc(pdf_url)}" target="_blank" rel="noopener noreferrer">'
        'মূল সরকারি নিয়োগ বিজ্ঞপ্তি (PDF) দেখুন ↗</a></p>'
    )
    if not excerpt or job.get("official_notice_verified") is not True:
        return (
            '<section class="extra-section official-notice">'
            '<h2>মূল সরকারি নিয়োগ বিজ্ঞপ্তি</h2>'
            '<p>অফিসিয়াল Teletalk PDF পাওয়া গেছে। এই PDF থেকে পদের বিস্তারিত লেখা স্বয়ংক্রিয়ভাবে পড়া যায়নি; '
            'যোগ্যতা, বয়সসীমা, বেতন ও আবেদনের শর্ত মূল বিজ্ঞপ্তিতে যাচাই করুন।</p>'
            f'{pdf_link}</section>'
        )
    lines = [line.strip() for line in excerpt.splitlines() if line.strip()]
    body = "".join(f"<p>{esc(line)}</p>" for line in lines)
    return (
        '<section class="extra-section official-notice">'
        '<h2>সরকারি মূল বিজ্ঞপ্তি থেকে সংগৃহীত তথ্য</h2>'
        '<p>এই অংশটি অফিসিয়াল Teletalk PDF থেকে পাঠযোগ্য লেখা হিসেবে নেওয়া হয়েছে। '
        'PDF-এ বিন্যাস বা শব্দ পড়ার ভুল থাকতে পারে; চূড়ান্ত শর্ত মূল বিজ্ঞপ্তিতে যাচাই করুন।</p>'
        f'<div class="official-text">{"".join(body)}</div>{pdf_link}</section>'
    )



def iso_date(value: object) -> str | None:
    """Accept only an exact calendar date in ISO YYYY-MM-DD format."""
    raw = str(value or "").strip()
    try:
        parsed = datetime.strptime(raw, "%Y-%m-%d")
    except ValueError:
        return None
    return raw if parsed.strftime("%Y-%m-%d") == raw else None


def build_job_posting_jsonld(job: dict, slug: str) -> str | None:
    """Build Google JobPosting JSON-LD only from a complete verified notice."""
    if not has_substantive_details(job):
        return None
    if job.get("official_notice_verified") is not True:
        return None
    if not safe_teletalk_notice_pdf_url(job.get("official_notice_pdf_url")):
        return None

    title = str(job.get("title") or "").strip()
    organization = str(job.get("organization") or "").strip()
    date_posted = iso_date(job.get("published_at"))
    valid_through = iso_date(job.get("deadline"))
    location = str(job.get("location") or "").strip()
    notice_text = str(job.get("official_notice_text") or "").strip()
    if (
        not title
        or not organization
        or not date_posted
        or not valid_through
        or not location
        or len(notice_text) < 450
    ):
        return None

    # The visible page links to the same official Teletalk application portal.
    apply_url = safe_url(job.get("application_url"))
    if not apply_url:
        candidate = safe_url(job.get("source_url"))
        host = (urlparse(candidate).hostname or "").lower().rstrip(".") if candidate else ""
        if (
            not candidate
            or not str(job.get("source_name") or "").startswith("Teletalk Alljobs")
            or not host.endswith(".teletalk.com.bd")
            or host == "teletalk.com.bd"
        ):
            return None
        apply_url = candidate

    # The description is taken from the verified official PDF and is escaped
    # before being embedded as HTML in the structured-data property.
    chunks = [
        part.strip()
        for part in re.split(r"(?<=[।.!?])\s+|\n+", notice_text)
        if part.strip()
    ]
    if not chunks:
        return None
    description_html = "".join(f"<p>{esc(part)}</p>" for part in chunks)

    job_code = str(job.get("job_code") or job.get("id") or "").strip()
    payload = {
        "@context": "https://schema.org",
        "@type": "JobPosting",
        "title": title,
        "description": description_html,
        "datePosted": date_posted,
        "validThrough": valid_through,
        "hiringOrganization": {
            "@type": "Organization",
            "name": organization,
        },
        "jobLocation": {
            "@type": "Place",
            "address": {
                "@type": "PostalAddress",
                "addressLocality": location,
                "addressCountry": "BD",
            },
        },
        "url": f"{SITE}/jobs/{slug}/",
    }
    if job_code:
        payload["identifier"] = {
            "@type": "PropertyValue",
            "name": organization,
            "value": job_code,
        }

    # Prevent untrusted source text from terminating the JSON-LD script.
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    ).replace(">", "\\u003e").replace("&", "\\u0026")


def render(job: dict, slug: str) -> str:
    title_raw = str(job.get("title") or "চাকরির বিজ্ঞপ্তি").strip()
    organization_raw = str(job.get("organization") or "প্রতিষ্ঠানের নাম মূল বিজ্ঞপ্তিতে যাচাই করুন").strip()
    title = esc(title_raw)
    organization = esc(organization_raw)
    source_name = esc(job.get("source_name") or "অফিসিয়াল উৎস")
    source_url = safe_url(job.get("source_url"))
    application_url = safe_url(job.get("application_url"))
    official_notice_page = safe_teletalk_notice_page_url(job.get("official_notice_page"))
    if (
        not official_notice_page
        and str(job.get("source_name") or "").startswith("Teletalk Alljobs")
        and str(job.get("job_code") or "").strip().isdigit()
    ):
        official_notice_page = safe_teletalk_notice_page_url(
            f"https://alljobs.teletalk.com.bd/exam-notices/{str(job.get('job_code')).strip()}"
        )
    category = "সরকারি চাকরি" if job.get("category") == "government" else "বেসরকারি চাকরি"
    location = esc(job.get("location") or job.get("district") or "")
    published = esc(job.get("published_at") or "")
    deadline = esc(job.get("deadline") or "")
    vacancy = esc(job.get("vacancy") or "")
    job_code = esc(job.get("job_code") or job.get("id") or "")
    detail_rows = []
    if published:
        detail_rows.append(f'<div class="item"><span>প্রকাশের তারিখ</span><strong>{published}</strong></div>')
    if deadline:
        detail_rows.append(f'<div class="item"><span>আবেদনের শেষ তারিখ</span><strong>{deadline}</strong></div>')
    if location:
        detail_rows.append(f'<div class="item"><span>কর্মস্থল</span><strong>{location}</strong></div>')
    if vacancy:
        detail_rows.append(f'<div class="item"><span>পদসংখ্যা</span><strong>{vacancy}</strong></div>')
    if job_code:
        detail_rows.append(f'<div class="item"><span>বিজ্ঞপ্তি / Job ID</span><strong>{job_code}</strong></div>')
    source_label = (
        "অনলাইন আবেদন পোর্টাল ↗"
        if str(job.get("source_name") or "").startswith("Teletalk Alljobs")
        else "মূল উৎসে সম্পূর্ণ বিজ্ঞপ্তি দেখুন ↗"
    )
    source_link = (
        f'<a class="button" href="{esc(source_url)}" target="_blank" rel="noopener noreferrer">{source_label}</a>'
        if source_url else '<p>এই বিজ্ঞপ্তির নির্ভরযোগ্য মূল লিংক পাওয়া যায়নি।</p>'
    )
    apply_link = (
        f'<a class="button secondary" href="{esc(application_url)}" target="_blank" rel="noopener noreferrer">অনলাইনে আবেদন ↗</a>'
        if application_url else ""
    )
    notice_page_link = (
        f'<a class="button secondary" href="{esc(official_notice_page)}" target="_blank" rel="noopener noreferrer">Teletalk-এর অফিসিয়াল বিজ্ঞপ্তি ↗</a>'
        if official_notice_page else ""
    )
    canonical = f"{SITE}/jobs/{slug}/"
    seo_title = esc(build_seo_title(title_raw, organization_raw))
    description = esc(build_meta_description(job, title_raw, organization_raw))
    robots = "index,follow" if has_substantive_details(job) else "noindex,follow"
    extra_sections = render_detail_sections(job)
    official_notice_section = render_official_notice_excerpt(job)
    job_posting_jsonld = build_job_posting_jsonld(job, slug)
    job_posting_script = (
        f'<script type="application/ld+json">{job_posting_jsonld}</script>'
        if job_posting_jsonld else ""
    )
    warning_note = (
        ""
        if has_substantive_details(job)
        else '<div class="notice"><strong>গুরুত্বপূর্ণ:</strong> এই পেজে এখনো পূর্ণ চাকরির বিবরণ যাচাই করা হয়নি। দায়িত্ব, যোগ্যতা, বেতন, বয়সসীমা ও অন্যান্য শর্ত মূল নিয়োগ বিজ্ঞপ্তিতে দেখুন।</div>'
    )
    return f'''<!doctype html>
<html lang="bn">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{seo_title}</title>
<meta name="description" content="{description}">
<meta name="robots" content="{robots}">
<link rel="canonical" href="{canonical}">
<meta property="og:type" content="article">
<meta property="og:title" content="{title} — {organization}">
<meta property="og:description" content="{description}">
<meta property="og:url" content="{canonical}">
{job_posting_script}
<style>
:root{{color-scheme:light;font-family:system-ui,-apple-system,"Noto Sans Bengali",sans-serif;background:#f4f8f5;color:#183b2b}}
*{{box-sizing:border-box}}body{{margin:0;line-height:1.65}}header{{background:#087b55;color:#fff;padding:16px 20px}}header a{{color:#fff;text-decoration:none;font-weight:800}}main{{max-width:820px;margin:28px auto;padding:0 16px}}.card{{background:#fff;border:1px solid #dce9df;border-radius:16px;padding:22px;box-shadow:0 8px 28px #163c2410}}.tag{{display:inline-block;background:#e8f5ed;color:#087b55;padding:4px 10px;border-radius:30px;font-size:13px;font-weight:700}}h1{{font-size:clamp(24px,5vw,34px);line-height:1.3;margin:14px 0 8px}}.org{{color:#52685a;font-weight:650}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin:22px 0}}.item{{padding:12px;background:#f5faf6;border-radius:10px;display:flex;flex-direction:column;gap:3px}}.item span{{font-size:13px;color:#607367}}.item strong{{overflow-wrap:anywhere}}.notice{{border-left:4px solid #d89b27;background:#fff8e9;padding:14px;border-radius:8px;margin:20px 0}}.official-text{{white-space:pre-line;overflow-wrap:anywhere;background:#f8fbf9;border:1px solid #e3ece5;border-radius:10px;padding:14px;max-height:680px;overflow:auto}}.official-text p{{margin:0 0 8px}}.extra-section{{border-top:1px solid #e3ece5;margin-top:18px;padding-top:12px}}.extra-section h2{{font-size:19px;margin:0 0 8px}}.extra-section p{{margin:7px 0}}.actions{{display:flex;flex-wrap:wrap;gap:10px;margin-top:18px}}.button{{display:inline-block;background:#087b55;color:#fff;text-decoration:none;padding:11px 16px;border-radius:9px;font-weight:700}}.secondary{{background:#e8f5ed;color:#087b55}}footer{{text-align:center;color:#6b7b70;font-size:13px;padding:26px}}@media(max-width:520px){{.card{{padding:17px}}}}
</style>
</head>
<body>
<header><a href="/">চাকরির খবর</a> · <a href="/all-jobs">সব চাকরি</a></header>
<main>
<article class="card">
<span class="tag">{category} · {source_name}</span>
<h1>{title}</h1>
<p class="org">{organization}</p>
<div class="grid">{''.join(detail_rows)}</div>
{extra_sections}
{official_notice_section}
{warning_note}
<div class="actions">{source_link}{notice_page_link}{apply_link}</div>
</article>
</main>
<footer><a href="/all-jobs">সব চাকরির তালিকা দেখুন</a> · <a href="/">হোম</a> · তথ্যের মূল উৎস: {source_name}</footer>
</body>
</html>
'''



def render_archive(jobs: list[dict]) -> str:
    """Render a static, crawlable directory linking to every generated job page."""
    cards: list[str] = []
    for job in jobs:
        if not isinstance(job, dict) or not job.get("title"):
            continue
        slug = slug_for(job)
        title = esc(job.get("title"))
        organization = esc(job.get("organization") or job.get("source_name") or "প্রতিষ্ঠানের নাম পাওয়া যায়নি")
        category = "সরকারি চাকরি" if job.get("category") == "government" else "বেসরকারি চাকরি"
        location = esc(job.get("location") or job.get("district") or "")
        published = esc(job.get("published_at") or "")
        deadline = esc(job.get("deadline") or "")
        vacancy = esc(job.get("vacancy") or "")
        details = []
        if published:
            details.append(f"<span>প্রকাশ: {published}</span>")
        if deadline:
            details.append(f"<span>শেষ তারিখ: {deadline}</span>")
        if location:
            details.append(f"<span>কর্মস্থল: {location}</span>")
        if vacancy:
            details.append(f"<span>পদ: {vacancy}</span>")
        source_url = safe_url(job.get("source_url"))
        source_link = (
            f'<p><a class="source" href="{esc(source_url)}" target="_blank" rel="noopener noreferrer">মূল বিজ্ঞপ্তি ↗</a></p>'
            if source_url else ""
        )
        cards.append(
            f'<article class="job"><div class="tag">{category}</div>'
            f'<h2><a href="/jobs/{slug}/">{title}</a></h2>'
            f'<p class="org">{organization}</p>'
            f'<div class="details">{"".join(details)}</div>{source_link}</article>'
        )
    if not cards:
        raise ValueError("Refusing to publish an empty all-jobs archive")
    return f"""<!doctype html>
<html lang="bn">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>সব চাকরির বিজ্ঞপ্তি | চাকরির খবর</title>
<meta name="description" content="বাংলাদেশের সরকারি ও বেসরকারি চাকরির বিজ্ঞপ্তি, পদ, প্রতিষ্ঠান, কর্মস্থল, প্রকাশের তারিখ ও আবেদনের শেষ তারিখ এক জায়গায় দেখুন।">
<meta name="robots" content="index,follow">
<link rel="canonical" href="{SITE}/all-jobs">
<meta property="og:type" content="website">
<meta property="og:title" content="সব চাকরির বিজ্ঞপ্তি | চাকরির খবর">
<meta property="og:description" content="বাংলাদেশের সরকারি ও বেসরকারি চাকরির বিজ্ঞপ্তির তালিকা।">
<meta property="og:url" content="{SITE}/all-jobs">
<link rel="stylesheet" href="./assets/ai-assistant.css">
<style>
:root{{font-family:system-ui,-apple-system,"Noto Sans Bengali",sans-serif;color:#183b2b;background:#f4f8f5}}*{{box-sizing:border-box}}body{{margin:0;line-height:1.65}}header{{background:#087b55;padding:16px 20px}}header a{{color:white;text-decoration:none;font-weight:800}}main{{max-width:980px;margin:24px auto;padding:0 16px}}.intro,.job{{background:#fff;border:1px solid #dce9df;border-radius:14px;padding:18px;margin:0 0 14px;box-shadow:0 6px 20px #163c240a}}.crumb{{font-size:14px;color:#627367}}.crumb a{{color:#087b55}}h1{{font-size:clamp(25px,5vw,34px);line-height:1.3;margin:12px 0}}h2{{font-size:19px;line-height:1.45;margin:8px 0}}.job h2 a{{color:#087b55;text-decoration:none}}.job h2 a:hover{{text-decoration:underline}}.org{{margin:0 0 9px;color:#53675b;font-weight:650}}.tag{{display:inline-block;font-size:12px;font-weight:700;color:#087b55;background:#e8f5ed;padding:3px 9px;border-radius:30px}}.details{{display:flex;flex-wrap:wrap;gap:8px 16px;color:#596c60;font-size:14px}}.source{{font-size:14px;color:#087b55;font-weight:700}}.count{{color:#64766b;font-size:14px}}footer{{text-align:center;color:#68796e;padding:26px;font-size:13px}}@media(max-width:560px){{.intro,.job{{padding:15px}}h2{{font-size:17px}}}}
</style>
</head>
<body>
<header><a href="/">চাকরির খবর</a><nav><a href="/all-jobs">সব চাকরি</a> · <a href="/government-jobs">সরকারি চাকরি</a> · <a href="/private-jobs">বেসরকারি চাকরি</a></nav></header>
<main>
<div class="intro"><nav class="crumb" aria-label="Breadcrumb"><a href="/">হোম</a> › সব চাকরি</nav><h1>বাংলাদেশের সব চাকরির বিজ্ঞপ্তি</h1><p>সরকারি ও বেসরকারি নিয়োগ বিজ্ঞপ্তির তালিকা। প্রতিটি পদের বিস্তারিত শর্ত ও আবেদনপদ্ধতি জানতে মূল নিয়োগ বিজ্ঞপ্তি যাচাই করুন।</p><p class="count">বর্তমানে {len(cards)}টি বিজ্ঞপ্তি তালিকাভুক্ত</p></div>
<section aria-label="চাকরির তালিকা">
{''.join(cards)}
</section>
</main>
<footer><a href="/">চাকরির খবরের হোমপেজে ফিরে যান</a> · আবেদন করার আগে নিয়োগদাতার মূল বিজ্ঞপ্তি যাচাই করুন।</footer>
<script src="./assets/ai-assistant.js" defer></script>
</body>
</html>
"""


def render_category_archive(jobs: list[dict], category_key: str) -> str:
    """Render an indexable, factual archive for one populated job category."""
    if category_key not in ("government", "private"):
        raise ValueError(f"Unsupported job category: {category_key}")
    selected = [
        job for job in jobs
        if isinstance(job, dict) and job.get("title") and job.get("category") == category_key
    ]
    if len(selected) < 5:
        raise ValueError(f"Refusing to publish a thin {category_key} archive")

    if category_key == "government":
        route = "/government-jobs"
        page_title = "সরকারি চাকরির খবর | নিয়োগ বিজ্ঞপ্তি | চাকরির খবর"
        description = "বাংলাদেশের সরকারি চাকরির খবর ও নিয়োগ বিজ্ঞপ্তি দেখুন। নিয়োগকারী দপ্তর, পদ, প্রকাশের তারিখ, আবেদনের শেষ তারিখ এবং পাওয়া গেলে মূল বিজ্ঞপ্তির লিংক দেখুন।"
        heading = "বাংলাদেশের সরকারি চাকরির খবর ও নিয়োগ বিজ্ঞপ্তি"
        intro = "বাংলাদেশের সরকারি দপ্তর, অধিদপ্তর, মন্ত্রণালয় ও স্বায়ত্তশাসিত প্রতিষ্ঠানের নিয়োগ বিজ্ঞপ্তি একসঙ্গে দেখুন। পদ, নিয়োগকারী প্রতিষ্ঠান, প্রকাশের তারিখ, আবেদনের শেষ তারিখ ও মূল বিজ্ঞপ্তির লিংক—মূল উৎসে যে তথ্য পাওয়া যায় তা দেখানো হয়। আবেদন করার আগে মূল বিজ্ঞপ্তিতে শিক্ষাগত যোগ্যতা, বয়সসীমা, আবেদন ফি ও অন্যান্য শর্ত নিশ্চিত করুন।"
    else:
        route = "/private-jobs"
        page_title = "বেসরকারি চাকরির খবর | নিয়োগ বিজ্ঞপ্তি | চাকরির খবর"
        description = "বাংলাদেশের বেসরকারি চাকরির খবর ও নিয়োগ বিজ্ঞপ্তি দেখুন। কোম্পানি, এনজিও, পদ, কর্মস্থল, আবেদনের শেষ তারিখ এবং পাওয়া গেলে মূল আবেদন লিংক দেখুন।"
        heading = "বাংলাদেশের বেসরকারি চাকরির খবর ও নিয়োগ বিজ্ঞপ্তি"
        intro = "বাংলাদেশের কোম্পানি, এনজিও ও বেসরকারি প্রতিষ্ঠানের নিয়োগ বিজ্ঞপ্তি একসঙ্গে দেখুন। প্রতিষ্ঠান, পদ, কর্মস্থল, প্রকাশের তারিখ, আবেদনের শেষ তারিখ ও মূল আবেদন লিংক—মূল উৎসে যে তথ্য পাওয়া যায় তা দেখানো হয়। আবেদন করার আগে নিয়োগদাতার নিজস্ব ওয়েবসাইটে যোগ্যতা, অভিজ্ঞতা, বেতন ও অন্যান্য শর্ত নিশ্চিত করুন।"

    cards = []
    for job in selected:
        title = esc(job.get("title"))
        organization = esc(job.get("organization") or job.get("source_name") or "প্রতিষ্ঠানের নাম পাওয়া যায়নি")
        slug = slug_for(job)
        published = esc(job.get("published_at") or "")
        deadline = esc(job.get("deadline") or "")
        location = esc(job.get("location") or job.get("district") or "")
        vacancy = esc(job.get("vacancy") or "")
        details = []
        for label, value in (("প্রকাশ", published), ("শেষ তারিখ", deadline), ("কর্মস্থল", location), ("পদ", vacancy)):
            if value:
                details.append(f"<span>{label}: {value}</span>")
        source_url = safe_url(job.get("source_url"))
        source_link = (
            f'<p><a class="source" href="{esc(source_url)}" target="_blank" rel="noopener noreferrer">মূল বিজ্ঞপ্তি ↗</a></p>'
            if source_url else ""
        )
        category_label = "সরকারি চাকরি" if category_key == "government" else "বেসরকারি চাকরি"
        cards.append(
            f'<article class="job"><span class="tag">{category_label}</span>'
            f'<h2><a href="/jobs/{slug}/">{title}</a></h2>'
            f'<p class="org">{organization}</p><div class="details">{"".join(details)}</div>{source_link}</article>'
        )

    return f"""<!doctype html>
<html lang="bn">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(page_title)}</title>
<meta name="description" content="{esc(description)}">
<meta name="robots" content="index,follow">
<link rel="canonical" href="{SITE}{route}">
<meta property="og:type" content="website"><meta property="og:locale" content="bn_BD">
<meta property="og:site_name" content="চাকরির খবর"><meta property="og:title" content="{esc(page_title)}">
<meta property="og:description" content="{esc(description)}"><meta property="og:url" content="{SITE}{route}">
<link rel="stylesheet" href="./assets/ai-assistant.css">
<style>
:root{{font-family:system-ui,-apple-system,"Noto Sans Bengali",sans-serif;color:#183b2b;background:#f4f8f5}}*{{box-sizing:border-box}}body{{margin:0;line-height:1.65}}header{{background:#087b55;padding:14px 20px;display:flex;justify-content:space-between;gap:14px;flex-wrap:wrap}}header a{{color:#fff;text-decoration:none;font-weight:800}}nav{{display:flex;gap:14px;flex-wrap:wrap;font-size:14px}}main{{max-width:980px;margin:24px auto;padding:0 16px}}.intro,.job{{background:#fff;border:1px solid #dce9df;border-radius:14px;padding:18px;margin:0 0 14px;box-shadow:0 6px 20px #163c240a}}.crumb{{font-size:14px;color:#627367}}.crumb a{{color:#087b55}}h1{{font-size:clamp(25px,5vw,34px);line-height:1.3;margin:12px 0}}h2{{font-size:19px;line-height:1.45;margin:8px 0}}.job h2 a,.source,footer a{{color:#087b55;text-decoration:none;font-weight:700}}.org{{margin:0 0 9px;color:#53675b;font-weight:650}}.tag{{display:inline-block;font-size:12px;font-weight:700;color:#087b55;background:#e8f5ed;padding:3px 9px;border-radius:30px}}.details{{display:flex;flex-wrap:wrap;gap:8px 16px;color:#596c60;font-size:14px}}.count{{color:#64766b;font-size:14px}}footer{{text-align:center;color:#68796e;padding:26px;font-size:13px}}@media(max-width:560px){{.intro,.job{{padding:15px}}h2{{font-size:17px}}}}
</style>
</head>
<body>
<header><a href="/">চাকরির খবর</a><nav aria-label="চাকরির বিভাগ"><a href="/all-jobs">সব চাকরি</a><a href="/government-jobs">সরকারি চাকরি</a><a href="/private-jobs">বেসরকারি চাকরি</a></nav></header>
<main>
<div class="intro"><div class="crumb"><a href="/">হোম</a> › <a href="/all-jobs">সব চাকরি</a> › { "সরকারি চাকরি" if category_key == "government" else "বেসরকারি চাকরি" }</div>
<h1>{heading}</h1><p>{intro}</p><p class="count">বর্তমানে {len(cards)}টি বিজ্ঞপ্তি তালিকাভুক্ত</p></div>
<section aria-label="{heading}">{"".join(cards)}</section>
</main>
<footer><a href="/all-jobs">সব চাকরির তালিকা</a> · <a href="/government-jobs">সরকারি চাকরি</a> · <a href="/private-jobs">বেসরকারি চাকরি</a> · <a href="/">হোম</a><p>আবেদনের আগে নিয়োগদাতার মূল বিজ্ঞপ্তি যাচাই করুন।</p></footer>
<script src="./assets/ai-assistant.js" defer></script>
</body></html>
"""


def trusted_home_job(job: dict) -> bool:
    """Match the homepage's client-side source allowlist before server rendering."""
    source_url = safe_url(job.get("source_url"))
    if not source_url:
        return False
    parsed = urlparse(source_url)
    host = (parsed.hostname or "").lower().rstrip(".")
    official_government = (
        host == "teletalk.com.bd" or host.endswith(".teletalk.com.bd")
        or host in {"erecruitment.bcc.gov.bd", "bcc.gov.bd"}
    )
    official_employers = any(
        host == domain or host.endswith("." + domain)
        for domain in (
            "pulsetechltd.com", "brac.net", "rsc-bd.org",
            "anfintbd.com", "career.fakirgroup.com",
        )
    )
    official_documents = (
        host == "datum.bd"
        and parsed.path.startswith("/ESDO/erp/HR/PDF/VacancyAnnouncement/")
        and parsed.path.lower().endswith(".pdf")
    )
    esdo_application = host == "datum.bd" and parsed.path.rstrip("/") == "/ESDO/career"
    return bool(
        parsed.scheme == "https"
        and (official_government or official_employers or official_documents
             or esdo_application or job.get("verified_company") is True)
    )


def render_home_job_card(job: dict, show_deadline: bool = False) -> str:
    title = esc(job.get("title") or "চাকরির বিজ্ঞপ্তি")
    organization = esc(job.get("organization") or job.get("source_name") or "প্রতিষ্ঠানের নাম পাওয়া যায়নি")
    category = "সরকারি চাকরি" if job.get("category") == "government" else "বেসরকারি চাকরি"
    published = esc(job.get("published_at") or "")
    deadline = esc(job.get("deadline") or "")
    location = esc(job.get("location") or job.get("workplace") or job.get("district") or "কর্মস্থল বিজ্ঞপ্তিতে নির্দিষ্ট নয়")
    source_url = safe_url(job.get("source_url"))
    source_link = (
        f'<a class="viewall" href="{esc(source_url)}" target="_blank" rel="noopener noreferrer">মূল বিজ্ঞপ্তি দেখুন ↗</a>'
        if source_url else ""
    )
    details = []
    if published:
        details.append(f"<small>প্রকাশ: {published}</small>")
    details.append(f"<small>📍 {location}</small>")
    if deadline:
        details.append(f"<div class=\"countdown\">শেষ তারিখ: {deadline}</div>")
    return (
        f'<article class="priority-job"><span class="new-tag">{category}</span>'
        f'<strong><a href="/jobs/{slug_for(job)}/" style="color:inherit;text-decoration:none">{title}</a></strong>'
        f'<small>{organization}</small>{"".join(details)}'
        f'<div style="margin-top:9px">{source_link}</div></article>'
    )


def render_homepage_job_sections(
    homepage: str, jobs: list[dict], now: datetime | None = None
) -> str:
    """Put real job links in the initial HTML so crawlers see listings without JavaScript."""
    instant = now or datetime.now(timezone.utc)
    today = instant.date().isoformat()
    trusted = [job for job in jobs if isinstance(job, dict) and job.get("title") and trusted_home_job(job)]
    upcoming = sorted(
        [job for job in trusted if str(job.get("deadline") or "")[:10] > today],
        key=lambda job: str(job.get("deadline") or "9999-12-31"),
    )[:5]
    def parsed_timestamp(value: object) -> datetime | None:
        raw = str(value or "").strip()
        if not raw:
            return None
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
        except ValueError:
            return None

    recent_candidates = []
    for job in trusted:
        published_at = parsed_timestamp(job.get("published_at"))
        new_until = parsed_timestamp(job.get("new_until"))
        if (new_until and new_until > instant) or (
            published_at and instant - published_at < timedelta(days=14)
        ):
            recent_candidates.append(job)
    recent = sorted(
        recent_candidates,
        key=lambda job: str(job.get("published_at") or job.get("first_seen") or job.get("collected_at") or ""),
        reverse=True,
    )[:6]

    if upcoming:
        deadline_cards = "".join(render_home_job_card(job, True) for job in upcoming)
        homepage, count = re.subn(
            r'(<div class="priority-list" id="deadlineList")[^>]*>.*?(</div></div></details>)',
            lambda match: match.group(1) + ">" + deadline_cards + match.group(2),
            homepage, count=1, flags=re.S,
        )
        if count != 1:
            raise ValueError("Homepage deadline list container was not found")
        homepage = homepage.replace(
            '<div class="priority-empty" id="deadlineEmpty">',
            '<div class="priority-empty" id="deadlineEmpty" hidden>', 1
        )
        homepage = re.sub(
            r'(<span class="priority-chip" id="deadlineChip">).*?(</span>)',
            lambda match: match.group(1) + str(len(upcoming)) + "টি চাকরি" + match.group(2),
            homepage, count=1, flags=re.S,
        )

    if recent:
        recent_cards = "".join(render_home_job_card(job, False) for job in recent)
        homepage, count = re.subn(
            r'(<div class="priority-list" id="newJobsList")[^>]*>.*?(</div></div></details>)',
            lambda match: match.group(1) + ">" + recent_cards + match.group(2),
            homepage, count=1, flags=re.S,
        )
        if count != 1:
            raise ValueError("Homepage recent jobs list container was not found")
        homepage = homepage.replace(
            '<div class="priority-empty" id="newJobsEmpty">',
            '<div class="priority-empty" id="newJobsEmpty" hidden>', 1
        )
        homepage = re.sub(
            r'(<span class="priority-chip" id="newJobsChip">).*?(</span>)',
            lambda match: match.group(1) + str(len(recent)) + "টি নতুন চাকরি" + match.group(2),
            homepage, count=1, flags=re.S,
        )
    return homepage


def generate() -> int:
    data = json.loads(FEED.read_text(encoding="utf-8"))
    jobs = data.get("jobs", [])
    if not isinstance(jobs, list):
        raise ValueError("jobs.json jobs must be a list")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    wanted: set[str] = set()
    for job in jobs:
        if not isinstance(job, dict) or not job.get("title"):
            continue
        slug = slug_for(job)
        if slug in wanted:
            raise ValueError(f"Duplicate job page slug: {slug}")
        wanted.add(slug)
        target = OUTPUT / slug / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        content = render(job, slug)
        if not target.exists() or target.read_text(encoding="utf-8") != content:
            target.write_text(content, encoding="utf-8")
    archive_jobs = [job for job in jobs if isinstance(job, dict) and job.get("title")]
    archive_content = render_archive(archive_jobs)
    if not ARCHIVE_PATH.exists() or ARCHIVE_PATH.read_text(encoding="utf-8") != archive_content:
        ARCHIVE_PATH.write_text(archive_content, encoding="utf-8")

    homepage_path = ROOT / "index.html"
    if homepage_path.exists():
        homepage = homepage_path.read_text(encoding="utf-8")
        updated_homepage = render_homepage_job_sections(homepage, archive_jobs)
        if updated_homepage != homepage:
            homepage_path.write_text(updated_homepage, encoding="utf-8")

    # Create focused public landing pages only when each category has enough listings.
    for category_key in ("government", "private"):
        category_path = ROOT / f"{category_key}-jobs.html"
        category_jobs = [job for job in archive_jobs if job.get("category") == category_key]
        if len(category_jobs) >= 5:
            category_content = render_category_archive(category_jobs, category_key)
            if not category_path.exists() or category_path.read_text(encoding="utf-8") != category_content:
                category_path.write_text(category_content, encoding="utf-8")
        elif category_path.exists():
            category_path.unlink()
    for child in OUTPUT.iterdir():
        if child.is_dir() and child.name not in wanted:
            shutil.rmtree(child)
    print(f"Generated {len(wanted)} crawlable factual job detail pages and updated all-jobs.html (without incomplete JobPosting schema).")
    return len(wanted)


if __name__ == "__main__":
    generate()
