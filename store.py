"""Manage a Gemini File Search Store and sync Markdown articles via the API."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import glob
import hashlib
import os
import re
import time

from dotenv import load_dotenv
from google import genai

from scraper import Article

load_dotenv()

STORE_NAME = os.getenv("STORE_NAME", "optibot-docs")
UPLOAD_WORKERS = int(os.getenv("UPLOAD_WORKERS", "4"))
CHUNK_SIZE = 400
CHUNK_OVERLAP = 50

# 400-token chunks keep step-by-step guides intact; 50-token overlap preserves context at boundaries
CHUNKING = {
    "white_space_config": {
        "max_tokens_per_chunk": CHUNK_SIZE,
        "max_overlap_tokens": CHUNK_OVERLAP,
    }
}


def get_client() -> genai.Client:
    """Build a Gemini client from GEMINI_API_KEY or API_KEY."""
    key = os.getenv("GEMINI_API_KEY") or os.getenv("API_KEY")
    if not key:
        raise SystemExit("Missing GEMINI_API_KEY (or API_KEY) environment variable")
    return genai.Client(api_key=key)


def get_or_create_store(client: genai.Client, name: str = STORE_NAME):
    """Return an existing File Search Store by display_name, or create a new one."""
    for s in client.file_search_stores.list():
        if s.display_name == name:
            return s
    return client.file_search_stores.create(config={"display_name": name})


def estimate_chunks(text: str) -> int:
    """Estimate sliding-window chunk count (Gemini indexes server-side without returning a count)."""
    words = len(text.split())
    if words <= CHUNK_SIZE:
        return 1
    step = CHUNK_SIZE - CHUNK_OVERLAP
    return 1 + -(-(words - CHUNK_SIZE) // step)


def delete_document(client: genai.Client, doc_name: str) -> None:
    """Force-delete a document and its chunks from the store."""
    client.file_search_stores.documents.delete(name=doc_name, config={"force": True})


def list_indexed_docs(client: genai.Client, store_name: str) -> dict[str, dict[str, str]]:
    """Map article_id -> {doc_name, hash} while pruning failed, empty, or duplicate docs."""
    indexed: dict[str, dict[str, str]] = {}
    for doc in client.file_search_stores.documents.list(parent=store_name):
        state = getattr(doc.state, "value", doc.state)
        if state == "STATE_FAILED" or getattr(doc, "size_bytes", 1) == 0:
            delete_document(client, doc.name)
            continue

        meta = {m.key: m.string_value for m in (doc.custom_metadata or []) if m.string_value}
        aid = meta.get("article_id")
        if not aid and doc.display_name:
            m = re.search(r"-(\d+)\.md$", doc.display_name)
            aid = m.group(1) if m else None
        if not aid:
            continue

        if aid in indexed:
            delete_document(client, doc.name)
            continue
        indexed[aid] = {"doc_name": doc.name, "hash": meta.get("hash", "")}
    return indexed


def classify_delta(articles: list[Article], indexed: dict[str, dict[str, str]]):
    """Partition articles into (to_add, to_update[(article, old_doc_name)], skipped)."""
    to_add, to_update, skipped = [], [], []
    for art in articles:
        cur = indexed.get(str(art.id))
        if cur is None:
            to_add.append(art)
        elif cur.get("hash") != art.hash:
            to_update.append((art, cur["doc_name"]))
        else:
            skipped.append(art)
    return to_add, to_update, skipped


def upload_article(
    client: genai.Client, store_name: str, art: Article, folder: str = "articles", retries: int = 3
) -> int:
    """Write an article to disk, upload it to Gemini File Search, and return its chunk estimate."""
    os.makedirs(folder, exist_ok=True)
    fname = f"{art.slug}.md"
    path = os.path.join(folder, fname)
    with open(path, "w", encoding="utf-8") as f:
        f.write(art.markdown)

    cfg = {
        "display_name": fname,
        "mime_type": "text/markdown",
        "chunking_config": CHUNKING,
        "custom_metadata": [
            {"key": "article_id", "string_value": str(art.id)},
            {"key": "hash", "string_value": art.hash},
        ],
    }
    for attempt in range(1, retries + 1):
        try:
            op = client.file_search_stores.upload_to_file_search_store(
                file=path, file_search_store_name=store_name, config=cfg
            )
            while not op.done:
                time.sleep(2)
                op = client.operations.get(op)
            if getattr(op, "error", None):
                raise RuntimeError(f"Indexing failed for {fname}: {op.error}")
            return estimate_chunks(art.markdown)
        except Exception:
            if attempt == retries:
                raise
            time.sleep(2 * attempt)
    return 0


def sync_articles(
    client: genai.Client,
    store_name: str,
    articles: list[Article],
    folder: str = "articles",
    workers: int = UPLOAD_WORKERS,
) -> dict[str, int]:
    """Sync articles with the store (add new, replace updated, skip unchanged) and log counts."""
    indexed = list_indexed_docs(client, store_name)
    to_add, to_update, skipped = classify_delta(articles, indexed)

    jobs = [("added", art, None) for art in to_add] + [
        ("updated", art, old_doc) for art, old_doc in to_update
    ]

    def _run(job):
        action, art, old_doc = job
        if old_doc:
            delete_document(client, old_doc)
        return action, art.slug, upload_article(client, store_name, art, folder)

    embedded_chunks = 0
    if jobs:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for i, fut in enumerate(as_completed([pool.submit(_run, j) for j in jobs]), 1):
                action, slug, chunks = fut.result()
                embedded_chunks += chunks
                print(f"[{i}/{len(jobs)}] {action}: {slug}.md (~{chunks} chunks)", flush=True)

    total_chunks = sum(estimate_chunks(a.markdown) for a in articles)
    print(
        f"Sync summary: added={len(to_add)} updated={len(to_update)} skipped={len(skipped)} "
        f"| embedded_now={len(jobs)} files (~{embedded_chunks} chunks) "
        f"| store_total={len(articles)} files (~{total_chunks} chunks, estimated)",
        flush=True,
    )
    return {"added": len(to_add), "updated": len(to_update), "skipped": len(skipped)}


def load_local_articles(folder: str = "articles") -> list[Article]:
    """Reconstruct Article objects from local Markdown files in `folder`."""
    out: list[Article] = []
    for path in sorted(glob.glob(os.path.join(folder, "*.md"))):
        m = re.search(r"^(.*)-(\d+)\.md$", os.path.basename(path))
        if not m:
            continue
        text = open(path, encoding="utf-8").read()
        url_m = re.search(r"^Article URL:\s*(\S+)", text, re.M)
        out.append(
            Article(
                id=int(m.group(2)),
                title=text.splitlines()[0].lstrip("# ").strip() if text else m.group(1),
                url=url_m.group(1) if url_m else "",
                slug=f"{m.group(1)}-{m.group(2)}",
                markdown=text,
                hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            )
        )
    return out


if __name__ == "__main__":
    client = get_client()
    store = get_or_create_store(client)
    print(f"Using File Search Store: {store.name} (display_name={store.display_name})", flush=True)
    arts = load_local_articles("articles")
    if not arts:
        raise SystemExit("No Markdown files in articles/. Run `python scraper.py` first.")
    sync_articles(client, store.name, arts)
