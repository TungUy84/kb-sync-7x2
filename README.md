# OptiBot Knowledge-Base Sync

## Chunking Strategy

Files are uploaded to a Gemini File Search Store with `max_tokens_per_chunk=400` and `max_overlap_tokens=50` (`store.py`).

Most OptiSigns support articles are short, step-by-step guides (roughly 150-350 words per section), so 400 tokens keeps a full procedure together without pulling in unrelated sections. The 50-token overlap avoids cutting numbered steps in half across chunk boundaries.

Each Markdown file starts with `# <Title>` and `Article URL: <url>` so the model can cite the original page directly. Since Gemini handles chunking server-side and does not return a chunk count in the API response, `store.py` logs the exact file count alongside a calculated chunk estimate:

```text
Using File Search Store: fileSearchStores/optibotdocs-d7xidlbt4fqn (display_name=optibot-docs)
Sync summary: added=0 updated=0 skipped=51 | embedded_now=0 files (~0 chunks) | store_total=51 files (~245 chunks, estimated)
```

