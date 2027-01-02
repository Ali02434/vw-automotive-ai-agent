from contextlib import closing
from unittest.mock import Mock

import pytest
import requests

import main
from agent import database, search, shops


@pytest.fixture
def config(monkeypatch, tmp_path):
    config = {"database": {"path": str(tmp_path / "test.db")}, "shop_source": "brave",
              "search_terms": ["Golf 8"], "exclude_domains": [], "limit": 10, "max_shops": 3,
              "llm": {"model": "test"}, "report_output": "excel", "report_folder": str(tmp_path)}
    monkeypatch.setattr(main, "loadconfig", lambda: config)
    monkeypatch.setenv("BRAVE_API_KEY", "fixture")
    return config


@pytest.mark.parametrize(("payload", "status", "code"), [
    ({"type": "search", "query": {"original": "Golf 8"}}, 200, 0),
    ({"type": "search", "query": {"original": "Golf 8"}, "web": {"results": {}}}, 200, 1),
    ({"type": "search", "query": {"original": "Golf 8"}, "web": {"results": [{"url": "bad"}]}}, 200, 1),
    ({}, 429, 1),
])
def test_brave_cli_distinguishes_empty_from_errors(monkeypatch, config, payload, status, code):
    response = requests.Response()
    response.status_code = status
    import json
    response._content = json.dumps(payload).encode()
    monkeypatch.setattr(search.requests, "get", lambda *args, **kwargs: response)
    assert main.main([]) == code
    with closing(database.connect(database.get_db_path(config))) as connection:
        expected = "failed" if code else "succeeded"
        assert connection.execute("SELECT status FROM search_runs").fetchone()[0] == expected


def test_failed_fetch_keeps_products_and_other_shops_running(monkeypatch, config):
    config.update(shop_source="config", shops=["https://bad.example", "https://good.example"])
    with closing(database.connect(database.get_db_path(config))) as connection:
        database.save_product({"url": "https://existing.example"}, connection)

    def fetch(url, **kwargs):
        if "bad" in url:
            raise requests.Timeout()
        return Mock(text="<html><p>Lesbar, ohne Produkt.</p></html>", headers={})

    monkeypatch.setattr(shops.requests, "get", fetch)
    assert main.main([]) == 0
    config["shops"].pop()
    assert main.main([]) == 1
    with closing(database.connect(database.get_db_path(config))) as connection:
        assert len(database.list_products(connection)) == 1
        assert connection.execute("SELECT count(*) FROM delta_reports").fetchone()[0] == 1
