"""Daily sync entrypoint: re-scrape Zendesk articles and upload only the delta."""
from datetime import datetime, timezone
import json
import os

from dotenv import load_dotenv

from scraper import MAX_ARTICLES, save, scrape
from store import STORE_NAME, estimate_chunks, get_client, get_or_create_store, sync_articles

load_dotenv()


def run() -> dict:
    started_at = datetime.now(timezone.utc).isoformat()
    print(f"[{started_at}] Starting knowledge-base sync (limit={MAX_ARTICLES})...", flush=True)

    articles = scrape(MAX_ARTICLES)
    save(articles)
    print(f"Scraped {len(articles)} clean Markdown articles from support.optisigns.com", flush=True)

    client = get_client()
    store = get_or_create_store(client, STORE_NAME)
    print(f"Target File Search Store: {store.name} ({store.display_name})", flush=True)

    counts = sync_articles(client, store.name, articles)
    summary = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "store": store.name,
        "articles_scraped": len(articles),
        "estimated_total_chunks": sum(estimate_chunks(a.markdown) for a in articles),
        **counts,
    }
    print(
        f"Job finished: added={counts['added']}, updated={counts['updated']}, skipped={counts['skipped']}",
        flush=True,
    )

    artifact_path = os.getenv("ARTIFACT_PATH")
    if artifact_path:
        os.makedirs(os.path.dirname(artifact_path) or ".", exist_ok=True)
        with open(artifact_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
    return summary


if __name__ == "__main__":
    run()
