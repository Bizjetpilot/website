"""BizJet Pilot News notifications, v0.3: previews, checks and TEST drafts only."""

import argparse
import html
import json
import os
import re
import subprocess
import sys
from datetime import date
from html.parser import HTMLParser
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

SAFE_MODE = True
ALLOW_DRAFT_CREATION = True
SITE_URL = "https://bizjetpilot.me"
NEWS_LIST_ID = 5  # Information only; never added to a draft.
BREVO_API_URL = "https://api.brevo.com/v3"
SENDER_NAME = "BizJet Pilot"
SENDER_EMAIL = "contact@bizjetpilot.me"
ROOT = Path(__file__).resolve().parent.parent
NEWS_DIR = "bizjetpilot-homepage/bizjetpilot-homepage/content/news"
TEMPLATE = ROOT / "scripts" / "templates" / "news-notification.html"
PREVIEW_DIR = ROOT / "email-previews"
LOGO_URL = os.environ.get("BIZJET_LOGO_URL", "").strip()


# Git: only the direct JSON files read by build.js are News articles.
def git(*args):
    return subprocess.check_output(
        ["git", *args], cwd=ROOT, encoding="utf-8", stderr=subprocess.PIPE
    )


def is_published(article):
    return isinstance(article, dict) and article.get("status") == "published"


def validate_article(article, filename):
    if not isinstance(article, dict):
        raise ValueError(f"Expected a News article object: {filename}")
    if not is_published(article):
        return article
    slug = article.get("slug")
    if not isinstance(slug, str):
        raise ValueError(f"Missing or invalid News slug: {filename}")

    # Match build.js: convert punctuation and spaces to single hyphens.
    slug = re.sub(r"[^a-z0-9]+", "-", slug.lower()).strip("-")
    if not slug:
        raise ValueError(f"Missing or invalid News slug: {filename}")
    title = article.get("title")
    if not isinstance(title, str) or not title.strip() or re.search(r"[\r\n]", title):
        raise ValueError(f"Missing or invalid News headline: {filename}")
    for key in ("date", "thumbnail", "summary", "simulator"):
        if article.get(key) is not None and not isinstance(article[key], str):
            raise ValueError(f"Invalid {key}: {filename}")
    return {**article, "slug": slug}


def read_article(commit, filename):
    # Never treat a Git read failure as a missing or unpublished article.
    raw = git("show", f"{commit}:{filename}")
    return validate_article(json.loads(raw.removeprefix("\ufeff")), filename)


def published_articles(commit):
    paths = git("ls-tree", "-r", "--name-only", "-z", commit, "--", NEWS_DIR)
    published = {}
    slugs = set()
    for filename in paths.split("\0"):
        if not filename.endswith(".json") or str(Path(filename).parent) != NEWS_DIR:
            continue
        article = read_article(commit, filename)
        if not is_published(article):
            continue
        slug = article["slug"]
        if slug in slugs:
            raise ValueError(f"Multiple published files use the same News URL: {slug}")
        slugs.add(slug)
        published[filename] = article
    return published


def find_new_articles(base, head):
    base, head = (
        git("rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").strip()
        for ref in (base, head)
    )
    git("merge-base", "--is-ancestor", base, head)
    previous = published_articles(base)
    current = published_articles(head)
    previous_slugs = {article["slug"] for article in previous.values()}
    articles = []
    for filename, article in current.items():
        slug = article["slug"]
        if filename in previous or slug in previous_slugs:
            continue
        articles.append(article)
    return articles


def load_test_article(filename):
    path = (ROOT / filename).resolve()
    if path.parent != (ROOT / NEWS_DIR).resolve() or path.suffix != ".json":
        raise ValueError("Choose one JSON file from the News directory.")
    article = validate_article(json.loads(path.read_text(encoding="utf-8-sig")), path.name)
    if not is_published(article):
        raise ValueError("Article is not published.")
    return article


# Use the existing branded HTML, including the Brevo unsubscribe placeholder.
def absolute_url(path):
    if not path:
        return ""
    if path.startswith(("https://", "http://")):
        return path.replace(" ", "%20")
    return urljoin(SITE_URL + "/", quote(path, safe="/%"))


def format_date(value):
    try:
        return date.fromisoformat(value).strftime("%d %B %Y")
    except (ValueError, TypeError):
        return value or ""


def article_url(article):
    return f"{SITE_URL}/news/{article['slug']}/"


def generate_email(article):
    template = TEMPLATE.read_text(encoding="utf-8-sig")
    image_url = absolute_url(article.get("thumbnail"))
    simulator = article.get("simulator") or ""
    if not image_url:
        template = re.sub(r'<img\s+src="%%ARTICLE_IMAGE%%"[^>]*>', "", template)
    if not simulator:
        template = template.replace(" &bull; %%SIMULATOR%%", "")
    if not LOGO_URL:
        print("NOTE: Logo URL not yet configured.")

    replacements = {
        "%%LOGO_URL%%": LOGO_URL,
        "%%ARTICLE_DATE%%": format_date(article.get("date")),
        "%%SIMULATOR%%": simulator,
        "%%ARTICLE_TITLE%%": article["title"],
        "%%ARTICLE_IMAGE%%": image_url,
        "%%ARTICLE_SUMMARY%%": article.get("summary") or "",
        "%%ARTICLE_URL%%": article_url(article),
        "%%YEAR%%": date.today().year,
    }
    for required in ("%%ARTICLE_TITLE%%", "%%ARTICLE_URL%%", "{{ unsubscribe }}"):
        if required not in template:
            raise ValueError(f"Required field missing from News template: {required}")

    def render(match):
        token = match.group()
        if token not in replacements:
            raise ValueError(f"Unknown News template field: {token}")
        value = html.escape(str(replacements[token]), quote=True)
        # Article text must not be interpreted as Brevo template instructions.
        return value.replace("{", "&#123;").replace("}", "&#125;")

    content = re.sub(r"%%[A-Z_]+%%", render, template)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    preview_file = PREVIEW_DIR / f"{article['slug']}.html"
    preview_file.write_text(content, encoding="utf-8")
    print(f"Article: {article['title']}")
    print(f"URL: {article_url(article)}")
    print(f"News list: #{NEWS_LIST_ID} (reference only, not assigned)")
    print(f"Preview: {preview_file.relative_to(ROOT)}")
    return preview_file


# Network safeguards. Never forward a Brevo API key or repeat a POST on redirect.
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_bytes(request, expected_status, max_bytes):
    with build_opener(NoRedirect).open(request, timeout=25) as response:
        if response.status != expected_status or response.geturl() != request.full_url:
            raise RuntimeError("Unexpected HTTP status or URL.")
        data = response.read(max_bytes + 1)
        if not data or len(data) > max_bytes:
            raise RuntimeError("Empty or oversized HTTP response.")
        length = response.headers.get("Content-Length")
        if length is not None and int(length) != len(data):
            raise RuntimeError("Incomplete HTTP response.")
        return response.headers.get_content_type(), data


class ArticlePage(HTMLParser):
    """Extract the headline and introductory paragraph generated by build.js."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.fields = {}
        self.active = None

    def handle_starttag(self, tag, attrs):
        classes = (dict(attrs).get("class") or "").split()
        if tag == "h1" or (tag == "p" and "lede" in classes):
            if tag in self.fields or self.active is not None:
                raise ValueError("Ambiguous News page.")
            self.fields[tag] = []
            self.active = tag

    def handle_data(self, data):
        if self.active is not None:
            self.fields[self.active].append(data)

    def handle_endtag(self, tag):
        if tag == self.active:
            self.active = None

    def matches(self, tag, expected):
        return tag in self.fields and (
            " ".join("".join(self.fields[tag]).split()) == " ".join(expected.split())
        )


def verify_public_article(article):
    request = Request(article_url(article), headers={
        "Accept": "text/html", "Cache-Control": "no-cache",
        "User-Agent": "BizJetPilot-News-Check/0.3",
    })
    try:
        content_type, data = request_bytes(request, 200, 4 * 1024 * 1024)
        if content_type != "text/html":
            raise RuntimeError("The public URL did not return an HTML page.")
        page = ArticlePage()
        page.feed(data.decode("utf-8-sig"))
        page.close()
        if page.active or not page.matches("h1", article["title"]):
            raise RuntimeError("The public headline is missing or different.")
        if not page.matches("p", article.get("summary") or ""):
            raise RuntimeError("The public summary is missing or different.")
    except HTTPError as error:
        raise RuntimeError(f"Public article check failed: HTTP {error.code}.") from None
    except (OSError, HTTPException, ValueError):
        raise RuntimeError("Unable to verify the public article.") from None
    print("PASS: Public article URL, headline and summary match.")


# Brevo is the persistent record. Only campaign names and IDs are used for matching.
def campaign_names(article):
    production = f"BizJet Pilot News - {article['slug']}"
    return {"TEST": f"TEST - {production}", "PRODUCTION": production}


def brevo_request(api_key, query=None, payload=None):
    if (query is None) == (payload is None):
        raise ValueError("Expected either a campaign lookup or a TEST draft.")
    url = f"{BREVO_API_URL}/emailCampaigns"
    if query is not None:
        url += "?" + urlencode(query)
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8") if payload is not None else None,
        headers={"accept": "application/json", "content-type": "application/json",
                 "api-key": api_key},
        method="POST" if payload is not None else "GET",
    )
    try:
        content_type, data = request_bytes(request, 201 if payload is not None else 200,
                                           16 * 1024 * 1024)
        if content_type != "application/json":
            raise RuntimeError("Unexpected Brevo response format.")
        result = json.loads(data.decode("utf-8-sig"))
        if not isinstance(result, dict):
            raise RuntimeError("Unexpected Brevo response.")
        return result
    except HTTPError as error:
        raise RuntimeError(f"Brevo API error: HTTP {error.code}.") from None
    except (OSError, HTTPException, ValueError):
        raise RuntimeError("Brevo connection or response failed.") from None


def campaign_id(record):
    value = record.get("id")
    if type(value) is not int or value <= 0:
        raise RuntimeError("Brevo returned an invalid campaign ID.")
    return value


def lookup_campaigns(article, api_key):
    names = campaign_names(article)
    keys = {name.casefold(): kind for kind, name in names.items()}
    matches = {kind: [] for kind in names}
    seen = set()
    total = None
    limit = 100
    # No status or date filter: existing drafts and completed campaigns both matter.
    for _ in range(100):
        result = brevo_request(api_key, query={
            "limit": limit, "offset": len(seen), "sort": "asc",
            "excludeHtmlContent": "true",
        })
        records = result.get("campaigns")
        count = result.get("count")
        if (not isinstance(records, list) or len(records) > limit
                or type(count) is not int or count < 0):
            raise RuntimeError("Invalid Brevo campaign list; stopping safely.")
        if total is None:
            total = count
        if count != total or len(seen) + len(records) > total:
            raise RuntimeError("Brevo campaign count changed or is inconsistent.")
        if not records and len(seen) != total:
            raise RuntimeError("Incomplete Brevo campaign list.")
        for record in records:
            if not isinstance(record, dict):
                raise RuntimeError("Invalid Brevo campaign record.")
            cid = campaign_id(record)
            name = record.get("name")
            if cid in seen or not isinstance(name, str) or not name.strip():
                raise RuntimeError("Repeated campaign ID or missing campaign name.")
            seen.add(cid)
            kind = keys.get(name.strip().casefold())
            if kind:
                matches[kind].append(cid)
        if len(seen) == total:
            print(f"PASS: Checked {total} Brevo campaign(s).")
            for kind, ids in matches.items():
                if ids:
                    print(f"Existing {kind} campaign(s): " + ", ".join(f"#{n}" for n in ids))
                else:
                    print(f"No matching {kind} campaign found.")
            return matches
    raise RuntimeError("Brevo lookup exceeded its safety limit.")


def create_brevo_draft(article, preview_file, *, check_only=False):
    if not SAFE_MODE or (not check_only and not ALLOW_DRAFT_CREATION):
        raise RuntimeError("TEST draft creation is disabled.")
    api_key = os.environ.get("BREVO_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("BREVO_API_KEY is not configured.")
    verify_public_article(article)
    matches = lookup_campaigns(article, api_key)
    if check_only:
        print("CHECK MODE: Read-only. No campaign created.")
        return None
    if matches["PRODUCTION"]:
        print("SKIP: Existing PRODUCTION campaign. No new draft created.")
        return None
    if matches["TEST"]:
        print("SKIP: Existing TEST campaign. No new draft created.")
        return None

    # Only TEST drafts are supported. Never attach recipients or schedule a send.
    payload = {
        "name": campaign_names(article)["TEST"],
        "subject": f"BizJet Pilot News | {article['title']}",
        "sender": {"name": SENDER_NAME, "email": SENDER_EMAIL},
        "type": "classic",
        "htmlContent": preview_file.read_text(encoding="utf-8"),
    }
    print("Creating one TEST draft without recipients or a send time.")
    try:
        result = brevo_request(api_key, payload=payload)
        cid = campaign_id(result)
    except RuntimeError as error:
        # A timeout can occur after Brevo accepted a draft. Never retry this POST.
        raise RuntimeError(f"{error} Check Brevo manually before retrying.") from None
    print(f"PASS: Brevo TEST draft created. Campaign ID: {cid}")
    return cid


def main():
    parser = argparse.ArgumentParser(description="BizJet Pilot News notifications")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--base", help="Earlier Git commit for preview comparison")
    source.add_argument("--preview-file", help="One published News JSON file")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--mode", choices=["preview", "check", "draft"], default="preview",
                        help="Local HTML, read-only checks, or a TEST draft")
    args = parser.parse_args()
    if args.mode != "preview" and not args.preview_file:
        parser.error("Check and draft modes require one explicit --preview-file.")
    if not SAFE_MODE:
        raise RuntimeError("Live sending is not implemented.")

    print("BIZJET PILOT - EMAIL NOTIFICATION ENGINE")
    print("VERSION 0.3")
    print(f"OPERATING MODE: {args.mode.upper()}")
    print("SAFE MODE: ENABLED")
    print("LIVE SENDING: DISABLED")
    if args.preview_file:
        articles = [load_test_article(args.preview_file)]
    else:
        articles = find_new_articles(args.base, args.head)
    print(f"Articles selected: {len(articles)}")

    for article in articles:
        preview_file = generate_email(article)
        if args.mode == "preview":
            print("PREVIEW MODE: No Brevo or website request made.")
        else:
            create_brevo_draft(article, preview_file, check_only=args.mode == "check")

    print("NOTIFICATION PROCESS COMPLETE")
    print("No emails sent.")
    print("No subscriber records modified.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError:
        sys.exit("FAIL: Git comparison failed. Check both commits and the checkout history.")
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(f"FAIL: {error}")
