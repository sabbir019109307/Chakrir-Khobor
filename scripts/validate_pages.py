from html.parser import HTMLParser
from pathlib import Path
import subprocess
import tempfile
import sys
import re
import xml.etree.ElementTree as ET

PAGES = [
    "index.html", "all-jobs.html", "site-admin.html", "collection-report.html", "candidate.html", "company-jobs.html", "career-guide.html", "employer-dashboard.html", "apply.html", "admin-reports.html",
    "about.html", "contact.html", "report.html", "privacy.html", "terms.html",
    "application-tracker.html", "cv-builder.html", "skill-test.html", "salary-guide.html",
]
NEW_TOOL_PAGES = [
    "application-tracker.html", "cv-builder.html", "skill-test.html", "salary-guide.html",
]
REQUIRED_SHELL_FILES = [
    "application-tracker.html", "cv-builder.html", "skill-test.html",
    "salary-guide.html", "employer-dashboard.html", "apply.html", "report", "site-admin.html", "tools-language.js", "collection-report",
]

class Scripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.current = None
        self.kind = "text/javascript"
        self.items = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "script":
            return
        attrs = dict(attrs)
        if "src" in attrs:
            return
        self.kind = (attrs.get("type") or "text/javascript").lower()
        if self.kind in ("application/ld+json", "application/json", "importmap"):
            self.current = None
        else:
            self.current = []

    def handle_data(self, data):
        if self.current is not None:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "script" and self.current is not None:
            self.items.append((self.kind, "".join(self.current)))
            self.current = None

def main():
    failures = []
    checked = 0
    tool_pages = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for page in PAGES:
            path = Path(page)
            if not path.exists():
                failures.append(f"{page}: file not found")
                continue
            content = path.read_text(encoding="utf-8")
            if page in NEW_TOOL_PAGES:
                tool_pages[page] = content
                if "./tools-language.js" not in content:
                    failures.append(f"{page}: shared language helper is not linked")
                if "rel=\"canonical\"" not in content:
                    failures.append(f"{page}: canonical URL is missing")
                if "<meta name=\"description\"" not in content:
                    failures.append(f"{page}: meta description is missing")
            parser = Scripts()
            parser.feed(content)
            for index, (kind, code) in enumerate(parser.items, 1):
                ext = ".mjs" if kind == "module" else ".js"
                temp = root / f"{path.stem}-{index}{ext}"
                temp.write_text(code, encoding="utf-8")
                result = subprocess.run(
                    ["node", "--check", str(temp)],
                    capture_output=True, text=True
                )
                checked += 1
                if result.returncode:
                    failures.append(f"{page} script {index}:\n{result.stderr.strip()}")

        external_scripts = ["tools-language.js", "assets/ai-assistant.js"]
        for external_name in external_scripts:
            external = Path(external_name)
            if not external.exists():
                failures.append(f"{external_name}: file not found")
                continue
            result = subprocess.run(
                ["node", "--check", str(external)],
                capture_output=True, text=True
            )
            checked += 1
            if result.returncode:
                failures.append(f"{external_name}:\n{result.stderr.strip()}")

        function_dir = Path("functions")
        if function_dir.exists():
            for function_script in sorted(function_dir.rglob("*.js")):
                temp = root / (function_script.stem + "-function.mjs")
                temp.write_text(function_script.read_text(encoding="utf-8"), encoding="utf-8")
                result = subprocess.run(
                    ["node", "--check", str(temp)],
                    capture_output=True, text=True
                )
                checked += 1
                if result.returncode:
                    failures.append(f"{function_script}:\n{result.stderr.strip()}")

    shell = Path("sw.js").read_text(encoding="utf-8") if Path("sw.js").exists() else ""
    candidate_page = Path("candidate.html").read_text(encoding="utf-8") if Path("candidate.html").exists() else ""
    expected_bn_schedule = "নতুন চাকরির বিজ্ঞপ্তি প্রতি ৩ ঘণ্টায় সংগ্রহ করা হয় এবং CV-এর সঙ্গে মিল প্রতি ৩০ মিনিটে পরীক্ষা করা হয়"
    expected_en_schedule = "new job notices are collected every 3 hours, and CV matches are checked every 30 minutes."
    if expected_bn_schedule not in candidate_page:
        failures.append("candidate.html: Bengali job collection/CV matching schedule copy is incorrect")
    if expected_en_schedule not in candidate_page:
        failures.append("candidate.html: English job collection/CV matching schedule copy is incorrect")
    cache_version = re.search(r"chakrir-khobor-shell-v(\d+)", shell)
    if not cache_version or int(cache_version.group(1)) < 83:
        failures.append("sw.js: cache version was not refreshed after the PWA update improvements")
    homepage = Path("index.html").read_text(encoding="utf-8") if Path("index.html").exists() else ""
    if "আপডেট পরীক্ষা" not in homepage or "registration.update()" not in homepage:
        failures.append("index.html: installed PWA manual update control is missing")

    report_page = Path("report.html").read_text(encoding="utf-8") if Path("report.html").exists() else ""
    if 'id="reportGuidance"' not in report_page or "মূল নিয়োগদাতা বা অফিসিয়াল বিজ্ঞপ্তির সঙ্গে" not in report_page:
        failures.append("report.html: guidance for submitting useful and safe reports is missing")
    for item in REQUIRED_SHELL_FILES:
        if item not in shell:
            failures.append(f"sw.js: {item} is not included in the offline shell cache")

    sitemap = Path("sitemap.xml")
    if not sitemap.exists():
        failures.append("sitemap.xml: file not found")
    else:
        try:
            tree = ET.parse(sitemap)
            locations = {node.text for node in tree.findall(".//{*}loc")}
            # Private/non-indexable tracker must stay out of the sitemap.
            # Public tool pages use their clean canonical routes (without .html).
            sitemap_routes = {
                "cv-builder.html": "/cv-builder",
                "skill-test.html": "/skill-test",
                "salary-guide.html": "/salary-guide",
            }
            for page, route in sitemap_routes.items():
                url = f"https://chakrir-khobor.pages.dev{route}"
                if url not in locations:
                    failures.append(f"sitemap.xml: missing canonical URL {url}")
            tracker_url = "https://chakrir-khobor.pages.dev/application-tracker"
            if tracker_url in locations:
                failures.append(f"sitemap.xml: non-indexable page must be excluded: {tracker_url}")
        except ET.ParseError as error:
            failures.append(f"sitemap.xml is invalid: {error}")

    if failures:
        print("\n\n".join(failures))
        sys.exit(1)
    print(
        f"Validation passed: {checked} JavaScript script blocks/files, "
        f"{len(PAGES)} HTML pages, PWA cache entries and sitemap URLs."
    )

if __name__ == "__main__":
    main()
