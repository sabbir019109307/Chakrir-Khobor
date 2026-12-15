from html.parser import HTMLParser
from pathlib import Path
import subprocess
import tempfile
import sys

PAGES = [
    "index.html", "candidate.html", "company-jobs.html", "career-guide.html",
    "about.html", "contact.html", "privacy.html", "terms.html",
    "application-tracker.html", "cv-builder.html", "skill-test.html", "salary-guide.html",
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
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for page in PAGES:
            path = Path(page)
            if not path.exists():
                failures.append(f"{page}: file not found")
                continue
            parser = Scripts()
            parser.feed(path.read_text(encoding="utf-8"))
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
        external = Path("tools-language.js")
        if external.exists():
            result = subprocess.run(
                ["node", "--check", str(external)],
                capture_output=True, text=True
            )
            checked += 1
            if result.returncode:
                failures.append(f"tools-language.js:\n{result.stderr.strip()}")
    if failures:
        print("\n\n".join(failures))
        sys.exit(1)
    print(f"JavaScript syntax check passed for {checked} script blocks/files across {len(PAGES)} pages.")

if __name__ == "__main__":
    main()
