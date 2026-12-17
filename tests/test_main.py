from types import SimpleNamespace as NS

import main
from scraper import Article


def test_main_run_wires_scrape_and_sync(monkeypatch, tmp_path):
    sample = [Article(id=1, title="T", url="https://x", slug="t-1", markdown="hello", hash="h1")]
    monkeypatch.setattr(main, "scrape", lambda limit: sample)
    monkeypatch.setattr(main, "save", lambda arts: None)
    monkeypatch.setattr(main, "get_client", lambda: "fake_client")
    monkeypatch.setattr(main, "get_or_create_store", lambda c, name: NS(name="stores/1", display_name=name))
    monkeypatch.setattr(main, "sync_articles", lambda c, s, arts: {"added": 0, "updated": 0, "skipped": 1})

    artifact = tmp_path / "last_run.json"
    monkeypatch.setenv("ARTIFACT_PATH", str(artifact))

    res = main.run()
    assert res["articles_scraped"] == 1
    assert res["skipped"] == 1
    assert artifact.exists()
