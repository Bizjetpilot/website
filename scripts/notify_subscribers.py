import argparse
import html
import json
import os
import re
import subprocess

from datetime import date
from pathlib import Path
from urllib.parse import quote, urljoin
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

# ==================================================
# BIZJET PILOT - EMAIL NOTIFICATION ENGINE
# # Version 0.2 - PREVIEW / DRAFT CAMPAIGNS
# ==================================================

SAFE_MODE = True

SITE_URL = "https://bizjetpilot.me"

NEWS_LIST_ID = 5
BREVO_API_URL = "https://api.brevo.com/v3"

SENDER_NAME = "BizJet Pilot"
SENDER_EMAIL = "contact@bizjetpilot.me"

ALLOW_DRAFT_CREATION = True
ROOT = Path(__file__).resolve().parent.parent

NEWS_DIR = (
    "bizjetpilot-homepage/"
    "bizjetpilot-homepage/content/news"
)

TEMPLATE = (
    ROOT / "scripts" / "templates"
    / "news-notification.html"
)

PREVIEW_DIR = ROOT / "email-previews"

LOGO_URL = os.environ.get("BIZJET_LOGO_URL", "")


# ==================================================
# GIT FUNCTIONS
# ==================================================

def git(*args):
    return subprocess.check_output(
        ["git", *args],
        cwd=ROOT,
        text=True,
        encoding="utf-8"
    )


def read_article(commit, filename):
    result = subprocess.run(
        ["git", "show", f"{commit}:{filename}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8"
    )

    if result.returncode != 0:
        return None

    return json.loads(result.stdout)


def is_published(article):
    return (
        isinstance(article, dict)
        and article.get("status") == "published"
    )


# ==================================================
# IDENTIFY NEWLY PUBLISHED NEWS
# ==================================================

def published_slugs(commit):
    files = git(
        "ls-tree", "-r", "--name-only",
        commit, "--", NEWS_DIR
    ).splitlines()

    slugs = set()

    for filename in files:
        if not filename.endswith(".json"):
            continue

        article = read_article(commit, filename)

        if is_published(article):
            slug = article.get("slug")

            if slug:
                slugs.add(slug)

    return slugs


def find_new_articles(base, head):

    previous_slugs = published_slugs(base)

    changed_files = git(
        "diff", "--name-only", "--no-renames",
        base, head, "--", NEWS_DIR
    ).splitlines()

    articles = []
    detected_slugs = set()

    for filename in changed_files:

        if not filename.endswith(".json"):
            continue

        current = read_article(head, filename)

        if not is_published(current):
            continue

        previous = read_article(base, filename)

        slug = current.get("slug", "")

        if not re.fullmatch(
            r"[a-zA-Z0-9][a-zA-Z0-9_-]*", slug
        ):
            raise ValueError(
                f"Missing or invalid slug: {filename}"
            )

        if is_published(previous):
            print(f"SKIP: Existing published article: {slug}")
            continue

        if slug in previous_slugs:
            print(f"SKIP: Previously published slug: {slug}")
            continue

        if slug in detected_slugs:
            print(f"SKIP: Duplicate slug: {slug}")
            continue

        detected_slugs.add(slug)
        articles.append(current)

    return articles


# ==================================================
# EMAIL GENERATION
# ==================================================

def escape(value):
    return html.escape(str(value), quote=True)


def absolute_url(path):

    if not path:
        return ""

    if path.startswith(("https://", "http://")):
        return path.replace(" ", "%20")

    return urljoin(
        SITE_URL + "/",
        quote(path, safe="/%")
    )


def format_date(value):
    try:
        return date.fromisoformat(value).strftime(
            "%d %B %Y"
        )
    except (ValueError, TypeError):
        return value or ""


def generate_email(article):

    template = TEMPLATE.read_text(
        encoding="utf-8-sig"
    )

    slug = article["slug"]

    article_url = f"{SITE_URL}/news/{slug}/"

    image_url = absolute_url(
        article.get("thumbnail", "")
    )

    replacements = {
        "%%LOGO_URL%%": LOGO_URL,
        "%%ARTICLE_DATE%%": format_date(
            article.get("date", "")
        ),
        "%%SIMULATOR%%": article.get("simulator", ""),
        "%%ARTICLE_TITLE%%": article.get("title", ""),
        "%%ARTICLE_IMAGE%%": image_url,
        "%%ARTICLE_SUMMARY%%": article.get("summary", ""),
        "%%ARTICLE_URL%%": article_url,
        "%%YEAR%%": date.today().year
    }

    for placeholder, value in replacements.items():
        template = template.replace(
            placeholder,
            escape(value)
        )

    if not LOGO_URL:
        print("NOTE: Logo URL not yet configured.")

    if not image_url:
        print("NOTE: Article has no featured image.")

    PREVIEW_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    preview_file = PREVIEW_DIR / f"{slug}.html"

    preview_file.write_text(
        template,
        encoding="utf-8"
    )

    print(f"Article: {article.get('title')}")
    print(f"URL: {article_url}")
    print(f"Brevo target list: {NEWS_LIST_ID}")
    print(f"Preview: {preview_file.relative_to(ROOT)}")
    print("HTML email preview generated.")
    print("No email sent during preview generation.")

    return preview_file

# ==================================================
# BREVO DRAFT CAMPAIGN CREATION
# ==================================================

def create_brevo_draft(article, preview_file):

    if not ALLOW_DRAFT_CREATION:
        raise RuntimeError(
            "Draft campaign creation is disabled."
        )

    api_key = os.environ.get("BREVO_API_KEY")

    if not api_key:
        raise RuntimeError(
            "BREVO_API_KEY is not configured."
        )

    html_content = preview_file.read_text(
        encoding="utf-8"
    )

    campaign_name = (
        f"TEST - BizJet Pilot News - "
        f"{article['slug']}"
    )

    payload = {
        "name": campaign_name,
        "subject": f"BizJet Pilot News | {article['title']}",
        "sender": {
            "name": SENDER_NAME,
            "email": SENDER_EMAIL
        },
        "type": "classic",
        "htmlContent": html_content
    }

    request = Request(
        f"{BREVO_API_URL}/emailCampaigns",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "accept": "application/json",
            "content-type": "application/json",
            "api-key": api_key
        },
        method="POST"
    )

    print("Creating Brevo draft campaign...")
    print(f"Campaign: {campaign_name}")
    print("No subscriber list assigned.")
    print("No send or schedule operation requested.")

    try:

        with urlopen(request, timeout=30) as response:

            result = json.loads(
                response.read().decode("utf-8")
            )

            campaign_id = result.get("id")

            if not campaign_id:
                raise RuntimeError(
                    "Brevo did not return a campaign ID."
                )

            print("PASS: Brevo draft campaign created.")
            print(f"Campaign ID: {campaign_id}")
            print("No email sent.")

            return campaign_id

    except HTTPError as error:

        raise RuntimeError(
            f"Brevo API error: HTTP {error.code}"
        ) from None

    except URLError:

        raise RuntimeError(
            "Brevo connection failed. Check Brevo "
            "before retrying to avoid duplicate drafts."
        ) from None



# ==================================================
# MAIN PROGRAM
# ==================================================

def main():

    parser = argparse.ArgumentParser(
        description="BizJet Pilot News notifications"
    )

    parser.add_argument("--base")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument(
        "--mode",
        choices=["preview", "draft"],
        default="preview",
        help="Preview only or create a Brevo draft"
    )
    parser.add_argument(
        "--preview-file",
        help="Generate a preview from an existing article"
    )

    args = parser.parse_args()

    print("=" * 55)
    print("BIZJET PILOT - EMAIL NOTIFICATION ENGINE")
    print("VERSION 0.2")
    print(f"OPERATING MODE: {args.mode.upper()}")
    print("SAFE MODE: ENABLED")
    print("LIVE SENDING: DISABLED")
    print("=" * 55)

    if not SAFE_MODE:
        raise RuntimeError(
            "Live sending is not implemented."
        )

    if args.preview_file:

        article_path = ROOT / args.preview_file

        article = json.loads(
            article_path.read_text(encoding="utf-8")
        )

        if not is_published(article):
            raise ValueError("Article is not published.")

        slug = article.get("slug", "")

        if not re.fullmatch(
            r"[a-zA-Z0-9][a-zA-Z0-9_-]*", slug
        ):
            raise ValueError("Invalid article slug.")

        articles = [article]

    else:

        if not args.base:
            parser.error(
                "--base or --preview-file is required"
            )

        articles = find_new_articles(
            args.base,
            args.head
        )

    print(f"Articles selected: {len(articles)}")

      if args.mode == "draft":

        if not args.preview_file:
            parser.error(
                "Draft mode requires an explicit test article."
            )

        if len(articles) != 1:
            raise RuntimeError(
                "Draft mode requires exactly one article."
            )

    for article in articles:

        preview_file = generate_email(article)

        if args.mode == "draft":
            create_brevo_draft(article, preview_file)
        else:
            print("PREVIEW MODE: No campaign created.")

    print("=" * 55)
    print("NOTIFICATION PROCESS COMPLETE")
    print("No emails sent.")
    print("No subscriber records modified.")
    print("=" * 55)


if __name__ == "__main__":
    main()
