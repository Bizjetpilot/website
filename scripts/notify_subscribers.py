import argparse
import html
import json
import os
import re
import subprocess

from datetime import date
from pathlib import Path
from urllib.parse import quote, urljoin


# ==================================================
# BIZJET PILOT - EMAIL NOTIFICATION ENGINE
# Version 0.1 - SAFE MODE / PREVIEW ONLY
# ==================================================

SAFE_MODE = True

SITE_URL = "https://bizjetpilot.me"

NEWS_LIST_ID = 5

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
    print("SAFE MODE: No campaign created.")
    print("SAFE MODE: No email sent.")

    return preview_file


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
        "--preview-file",
        help="Generate a preview from an existing article"
    )

    args = parser.parse_args()

    print("=" * 55)
    print("BIZJET PILOT - EMAIL NOTIFICATION ENGINE")
    print("VERSION 0.1")
    print("SAFE MODE: ENABLED")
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

    for article in articles:
        generate_email(article)

    print("=" * 55)
    print("NOTIFICATION PROCESS COMPLETE")
    print("No emails sent.")
    print("No subscriber records modified.")
    print("=" * 55)


if __name__ == "__main__":
    main()
