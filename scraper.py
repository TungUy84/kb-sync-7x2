"""Fetch articles from the Zendesk Help Center API and convert them to clean Markdown."""
import os
import hashlib
import re
from dataclasses import dataclass
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from markdownify import markdownify as md

load_dotenv()

BASE = "https://support.optisigns.com"
API = f"{BASE}/api/v2/help_center/en-us/articles.json?per_page=100"
MAX_ARTICLES = int(os.getenv("MAX_ARTICLES", "50"))
# Articles that must always be included (needed for the sanity-check question
# "How do I add a YouTube video?")
PINNED_IDS = [360051014713]


@dataclass
class Article:
    id: int
    title: str
    url: str
    slug: str
    markdown: str
    hash: str


def slugify(text: str) -> str:
    """Turn a title into a lowercase, dash-separated slug used as the file name."""
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:80] or "article"


def html_to_markdown(html: str) -> str:
    """Strip non-content HTML, then convert to Markdown (keeps headings, code, links)."""
    soup = BeautifulSoup(html or "", "html.parser")
    # Remove tags that are not article content
    for tag in soup(["script", "style", "nav", "iframe", "noscript", "form", "button"]):
        tag.decompose()
    # Resolve relative links/images to full URLs 
    for a in soup.find_all("a", href=True):
        if not a["href"].startswith("#"):  # keep in-page anchors untouched
            a["href"] = urljoin(BASE, a["href"])
    for img in soup.find_all("img", src=True):
        img["src"] = urljoin(BASE, img["src"])
    text = md(str(soup), heading_style="ATX", code_language="")
    # Normalize non-breaking / zero-width characters 
    text = text.replace("\u00a0", " ").replace("\u200b", "")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def to_article(raw: dict) -> Article:
    body = html_to_markdown(raw.get("body", ""))
    url = raw["html_url"]
    content = f"# {raw['title']}\n\nArticle URL: {url}\n\n{body}\n"
    return Article(
        id=raw["id"],
        title=raw["title"],
        url=url,
        slug=f"{slugify(raw['title'])}-{raw['id']}",
        markdown=content,
        hash=hashlib.sha256(content.encode("utf-8")).hexdigest(),
    )


def fetch_raw(limit: int) -> list[dict]:
    """Call the Zendesk API with pagination and return up to `limit` articles (plus pinned ones)."""
    out, url = [], API
    while url and len(out) < limit:
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        data = r.json()
        # Skip drafts and articles with an empty body to avoid empty .md files
        out += [a for a in data["articles"] if not a.get("draft") and a.get("body")]
        url = data.get("next_page")
    out = out[:limit]
    have = {a["id"] for a in out}
    for pid in PINNED_IDS:
        if pid not in have:
            r = requests.get(f"{BASE}/api/v2/help_center/en-us/articles/{pid}.json", timeout=30)
            if r.ok:
                out.append(r.json()["article"])
    return out


def scrape(limit: int = MAX_ARTICLES) -> list[Article]:
    return [to_article(a) for a in fetch_raw(limit)]


def save(articles: list[Article], folder: str = "articles") -> None:
    os.makedirs(folder, exist_ok=True)
    for a in articles:
        with open(os.path.join(folder, f"{a.slug}.md"), "w", encoding="utf-8") as f:
            f.write(a.markdown)


if __name__ == "__main__":
    arts = scrape()
    save(arts)
    print(f"Saved {len(arts)} articles to articles/")
