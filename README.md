# Knowledge-Base Sync (`kb-sync-7x2`)

Automated pipeline that pulls help-center articles via the Zendesk API, converts them to clean Markdown, and syncs deltas into a Google Gemini File Search Store for an OptiBot support assistant.

## Setup

1. Requires Python 3.11+ (or Docker) and a Gemini API key from [Google AI Studio](https://aistudio.google.com/).
2. Install dependencies and configure environment variables:

```bash
pip install -r requirements.txt
cp .env.sample .env
```

Set `GEMINI_API_KEY` inside `.env` (optional settings: `STORE_NAME`, `GEMINI_MODEL`, `MAX_ARTICLES`, `UPLOAD_WORKERS`).

## How to Run Locally

```bash
# Run full scrape + delta upload once
python main.py

# Query the assistant ("How do I add a YouTube video?" by default)
python ask.py

# Launch local OptiBot web chat UI (http://localhost:8000)
python app.py

# Run unit tests
pytest
```

**Run with Docker** (runs once and exits `0`):

```bash
docker build -t kb-sync .
docker run --rm -e API_KEY=<your_gemini_api_key> kb-sync main.py
```

## Chunking Strategy & Delta Detection

Files are uploaded to a Gemini File Search Store with `max_tokens_per_chunk=400` and `max_overlap_tokens=50` (`store.py`).

Most support articles are short, step-by-step guides (roughly 150-350 words per section), so 400 tokens keeps a full procedure together without pulling in unrelated sections. The 50-token overlap avoids cutting numbered steps in half across chunk boundaries.

Each Markdown file starts with `# <Title>` and `Article URL: <url>` so the model can cite the original page directly, and stores its `article_id` and SHA-256 `hash` in `custom_metadata` on the store so stateless daily containers can detect `added`, `updated`, and `skipped` articles without local state files. Since Gemini handles chunking server-side and does not return a chunk count in the API response, `store.py` logs the exact file count alongside a calculated chunk estimate:

```text
Using File Search Store: fileSearchStores/optibotdocs-d7xidlbt4fqn (display_name=optibot-docs)
Sync summary: added=0 updated=0 skipped=51 | embedded_now=0 files (~0 chunks) | store_total=51 files (~245 chunks, estimated)
```

## Daily Job Logs

Scheduled once per day (`0 2 * * *` UTC) as a Docker Cron Job on Render (`render.yaml`):

- Render Cron Job Logs (requires workspace login): https://dashboard.render.com/cron/crn-dchs35mgekts73bib2ag/logs
- Last run log snapshot (`assets/screenshot/render-run-log.png`):

![Render daily cron job logs](assets/screenshot/render-run-log.png)

## Assistant Sanity Check

Sample query: **"How do I add a YouTube video?"** (verified in Google AI Studio API Logs and CLI):

![Google AI Studio assistant response with citations](assets/screenshot/ai-studio-api-log.png)

![CLI sanity check response](assets/screenshot/terminal-check.png)
