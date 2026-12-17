"""Query the OptiBot Gemini assistant backed by the File Search Store."""
import os
import re
import sys

from dotenv import load_dotenv
from google.genai import types

from store import STORE_NAME, get_client, get_or_create_store

load_dotenv()

# Verbatim system prompt required by the specification
SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
• Tone: helpful, factual, concise.
• Only answer using the uploaded docs.
• Max 5 bullet points; else link to the doc.
• Cite up to 3 "Article URL:" lines per reply."""

DEFAULT_QUESTION = "How do I add a YouTube video?"
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


def ask(question: str = DEFAULT_QUESTION) -> str:
    """Send a question to Gemini with the File Search tool attached."""
    client = get_client()
    store = get_or_create_store(client, STORE_NAME)
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=question,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=[
                types.Tool(
                    file_search=types.FileSearch(file_search_store_names=[store.name])
                )
            ],
            temperature=0.0,
        ),
    )
    text = (response.text or "").strip()

    # Fallback: append Article URL lines from retrieved chunks if omitted by the model
    gm = response.candidates[0].grounding_metadata if response.candidates else None
    urls: list[str] = []
    if gm and gm.grounding_chunks:
        for ch in gm.grounding_chunks:
            ctx = getattr(ch, "retrieved_context", None)
            chunk_text = getattr(ctx, "text", "") or ""
            for url in re.findall(r"Article URL:\s*(https://\S+)", chunk_text):
                if url not in urls:
                    urls.append(url)

    if urls and "Article URL:" not in text:
        citations = "\n".join(f"Article URL: {u}" for u in urls[:3])
        text = f"{text}\n\n{citations}"
    return text


if __name__ == "__main__":
    query = " ".join(sys.argv[1:]).strip() or DEFAULT_QUESTION
    print(f"Question: {query}\n" + "-" * 60)
    print(ask(query))
