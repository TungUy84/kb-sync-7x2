"""Unit tests for HTML-to-Markdown normalization and article metadata."""
import scraper


def test_slugify():
    assert scraper.slugify("How to Use YouTube with OptiSigns!") == "how-to-use-youtube-with-optisigns"
    assert scraper.slugify("   ") == "article"


def test_html_to_markdown_cleans_noise_and_preserves_structure():
    html = """
    <nav>Top menu</nav>
    <script>alert(1)</script>
    <h2>Setup\u00a0Steps\u200b</h2>
    <p>Jump to <a href="#Deploy">Deploy</a> or read <a href="/hc/en-us/articles/123">Guide</a>.</p>
    <pre><code>docker run -e API_KEY=xxx app</code></pre>
    """
    out = scraper.html_to_markdown(html)
    assert "Top menu" not in out
    assert "alert(1)" not in out
    assert "\u00a0" not in out and "\u200b" not in out
    assert "## Setup Steps" in out
    assert "[Deploy](#Deploy)" in out
    assert "[Guide](https://support.optisigns.com/hc/en-us/articles/123)" in out
    assert "docker run -e API_KEY=xxx app" in out


def test_to_article_adds_url_header_and_stable_hash():
    raw = {
        "id": 42,
        "title": "Sample Guide",
        "html_url": "https://support.optisigns.com/hc/en-us/articles/42-Sample-Guide",
        "body": "<p>Hello world</p>",
    }
    a1 = scraper.to_article(raw)
    a2 = scraper.to_article(raw)
    assert a1.slug == "sample-guide-42"
    assert "Article URL: https://support.optisigns.com/hc/en-us/articles/42-Sample-Guide" in a1.markdown
    assert a1.hash == a2.hash

    changed = scraper.to_article({**raw, "body": "<p>Updated text</p>"})
    assert changed.hash != a1.hash
