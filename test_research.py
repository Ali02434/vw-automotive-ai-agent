"""Prüft den Suchlauf mit simulierten Anbietern und einer echten Testdatenbank."""

import json
from contextlib import nullcontext
from unittest.mock import Mock

import pytest

import main
from agent import database, llm, research, settings, shops


def tool_reply(name, **arguments):
    """Bildet Ollamas Antwort mit einem angeforderten Werkzeug nach."""
    return {"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": name, "arguments": arguments}}
    ]}


def api_response(message):
    """Verpackt eine strukturierte Antwort eines externen Dienstes."""
    return Mock(is_redirect=False, **{"json.return_value": message})


def test_cli_reads_ranked_results_through_model_tools_and_saves_product(
    tmp_path, monkeypatch, caplog
):
    """Startet den regulären Einstiegspunkt mit den HTTP-Antworten eines Suchlaufs."""
    caplog.set_level("INFO")
    config = {
        "search_limit": 2, "pages_per_result": 2, "limit": 1,
        "llm": {"model": "qwen3:8b", "url": "http://ollama.example"},
        "database": {"path": str(tmp_path / "products.db")},
    }
    monkeypatch.setattr(main, "loadconfig", lambda: config)
    monkeypatch.setattr(database, "loadconfig", lambda: config)

    first = "https://a.example/"
    category = "https://b.example/"
    product = "https://b.example/fahrwerk"
    foreign = "https://extern.example/produkt"
    browser = Mock()
    browser.search_google.return_value = [first, category]
    browser.read_page.side_effect = [
        shops.WebError("Browser: Die Seite lieferte HTTP 404."),
        {"url": category, "content": "Fahrwerke", "links": [("Extern", foreign), ("Produkt", product)]},
        {"url": product, "content": "Gewindefahrwerk, 499,90 EUR", "links": []},
    ]
    monkeypatch.setattr(main, "browser_session", lambda: nullcontext(browser))
    replies = iter([
        tool_reply("search_google"),
        tool_reply("read_page", page_id=0),
        {"role": "assistant", "content": ""},
        tool_reply("read_page", page_id=0),
        tool_reply("read_page", page_id=1),
        {"role": "assistant", "content": json.dumps({"products": [{
            "page_id": 1, "name": "Gewindefahrwerk", "beschreibung": None, "preis": 499.90,
        }]})},
    ])

    def post(url, *, json, **kwargs):
        assert url == "http://ollama.example/api/chat"
        if "format" in json:
            assert json["format"] == llm.PRODUCT_SCHEMA
            assert "Gewindefahrwerk" in json["messages"][-1]["content"]
        elif "links" in json["messages"][-1]["content"]:
            assert foreign not in json["messages"][-1]["content"]
        return api_response({"message": next(replies)})

    monkeypatch.setattr(llm.requests, "post", post)

    assert main.main() == 0
    browser.search_google.assert_called_once_with(main.SEARCH_TOPIC, 2)
    assert [call.args[0] for call in browser.read_page.call_args_list] == [first, category, product]
    assert "HTTP 404" in caplog.text
    rows = database.list_products()
    assert len(rows) == 1
    assert rows[0]["url"] == product
    assert rows[0]["preis"] == 499.90


def test_research_rejects_model_fabricated_link_ids(monkeypatch):
    chat = Mock(side_effect=[
        tool_reply("search_google"),
        tool_reply("read_page", page_id=99),
        tool_reply("read_page", page_id=0),
    ])
    url = "https://shop.example/"
    browser = Mock()
    browser.search_google.return_value = [url]
    browser.read_page.return_value = {"url": url, "content": "Shop ohne passendes Produkt", "links": []}
    monkeypatch.setattr(research, "chat", chat)
    monkeypatch.setattr(research, "extract_products", Mock(return_value=[]))

    config = {"search_limit": 1, "pages_per_result": 2, "limit": 100}
    assert list(research.research_products(config, "Thema", browser)) == []
    browser.read_page.assert_called_once_with(url)


def test_extraction_rejects_unread_sources(monkeypatch):
    monkeypatch.setattr(llm, "chat", Mock(return_value={"content": json.dumps({
        "products": [{"page_id": 4, "name": "Unbelegt", "beschreibung": None, "preis": None}]
    })}))
    with pytest.raises(llm.ModelError, match="unbelegte Quellseite"):
        llm.extract_products({}, "Kfz-Tuning-Teile", {
            0: {"url": "https://shop.example/", "text": "Eine Produktbeschreibung."}
        })


@pytest.mark.parametrize("topic", ["Kfz-Tuning-Teile", "Ersatzteile für klassische Fahrräder"])
def test_search_uses_the_configured_topic_even_with_no_results(monkeypatch, topic):
    chat = Mock(return_value=tool_reply("search_google"))
    browser = Mock()
    browser.search_google.return_value = []
    monkeypatch.setattr(research, "chat", chat)
    config = {"search_limit": 5, "pages_per_result": 3, "limit": 100}

    assert list(research.research_products(config, topic, browser)) == []
    assert chat.call_args.args[1][-1]["content"] == topic
    browser.search_google.assert_called_once_with(topic, 5)


def test_all_reader_failures_do_not_look_like_an_empty_search(monkeypatch):
    url = "https://shop.example/"
    monkeypatch.setattr(research, "chat", Mock(side_effect=[
        tool_reply("search_google"), tool_reply("read_page", page_id=0)
    ]))
    browser = Mock()
    browser.search_google.return_value = [url]
    browser.read_page.side_effect = shops.WebError("Timeout")
    config = {"search_limit": 5, "pages_per_result": 1, "limit": 100}

    with pytest.raises(shops.WebError, match="Keiner der Google-Treffer"):
        list(research.research_products(config, "Thema", browser))


def test_config_rejects_invalid_search_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "PROJECT_ROOT", tmp_path)
    (tmp_path / "config.yaml").write_text("search_limit: true", encoding="utf-8")
    with pytest.raises(ValueError, match="search_limit"):
        settings.loadconfig()
