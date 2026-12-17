"""Lấy bài viết từ Zendesk Help Center và chuyển sang Markdown sạch."""
import hashlib
import re
from dataclasses import dataclass
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from markdownify import markdownify as md

BASE = "https://support.optisigns.com"
API = f"{BASE}/api/v2/help_center/en-us/articles.json?per_page=100"
# Bài bắt buộc phải có (dùng cho câu hỏi test "How do I add a YouTube video?")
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
    """Đổi tiêu đề thành slug dùng làm tên file."""
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:80] or "article"


def html_to_markdown(html: str) -> str:
    """Làm sạch HTML rồi chuyển sang Markdown (giữ heading, code, link)."""
    soup = BeautifulSoup(html or "", "html.parser")
    # Bỏ các thẻ không phải nội dung
    for tag in soup(["script", "style", "nav", "iframe", "noscript", "form", "button"]):
        tag.decompose()
    # Chuyển link/ảnh tương đối thành URL đầy đủ để không bị hỏng
    for a in soup.find_all("a", href=True):
        if not a["href"].startswith("#"):  # giữ nguyên link neo nội bộ
            a["href"] = urljoin(BASE, a["href"])
    for img in soup.find_all("img", src=True):
        img["src"] = urljoin(BASE, img["src"])
    text = md(str(soup), heading_style="ATX", code_language="")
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
    """Gọi API Zendesk, có phân trang, lấy tối đa `limit` bài (kèm bài ghim)."""
    out, url = [], API
    while url and len(out) < limit:
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        data = r.json()
        out += [a for a in data["articles"] if not a.get("draft")]
        url = data.get("next_page")
    out = out[:limit]
    have = {a["id"] for a in out}
    for pid in PINNED_IDS:
        if pid not in have:
            r = requests.get(f"{BASE}/api/v2/help_center/en-us/articles/{pid}.json", timeout=30)
            if r.ok:
                out.append(r.json()["article"])
    return out


def scrape(limit: int = 50) -> list[Article]:
    return [to_article(a) for a in fetch_raw(limit)]


def save(articles: list[Article], folder: str = "articles") -> None:
    import os

    os.makedirs(folder, exist_ok=True)
    for a in articles:
        with open(os.path.join(folder, f"{a.slug}.md"), "w", encoding="utf-8") as f:
            f.write(a.markdown)


if __name__ == "__main__":
    arts = scrape(50)
    save(arts)
    print(f"Đã lưu {len(arts)} bài vào articles/")
