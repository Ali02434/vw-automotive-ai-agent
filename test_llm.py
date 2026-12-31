import json
from contextlib import closing
from unittest.mock import Mock

import pytest

import main
from agent import database, llm, report, settings


SOURCE_URL = "https://shop.example/golf-8/klappenauspuff?variante=2"
SHOP_PAGE = """
Klappenauspuff Golf 8 GTI. Der Klappenauspuff regelt den Abgasklang.
Kategorie: Abgasanlage. Preis: 699,90 €. Laut Anbieter eintragungspflichtig.
"""
FULL_REPLY = {
    "name": "Klappenauspuff Golf 8 GTI",
    "bereich": "Antriebsstrang",
    "kategorie": "Abgasanlage",
    "modifikation": "Klappenauspuff",
    "beschreibung": "Regelt den Abgasklang.",
    "legalitaet": "eintragungspflichtig",
    "preis": 699.90,
    "tags": ["Sound"],
}


@pytest.fixture
def config():
    return settings.loadconfig()


def mock_model(monkeypatch, reply):
    response = Mock()
    response.json.return_value = {"response": json.dumps(reply)}
    post = Mock(return_value=response)
    monkeypatch.setattr(llm.requests, "post", post)
    return post


def test_extracts_product_fields_from_a_shop_page(monkeypatch, config):
    post = mock_model(monkeypatch, FULL_REPLY)

    assert llm.extract_info(SHOP_PAGE, config, source_url=SOURCE_URL) == {
        **FULL_REPLY,
        "quelle": "shop.example",
        "quellentyp": "Shop",
        "url": SOURCE_URL,
    }
    request = post.call_args.kwargs["json"]
    assert "Klappenauspuff Golf 8 GTI" in request["prompt"]
    assert set(request["format"]["required"]) == FULL_REPLY.keys()
    assert "url" not in request["format"]["properties"]
    assert "abgasanlage" in request["format"]["properties"]["kategorie"]["enum"]
    assert "klappenauspuff" in request["format"]["properties"]["modifikation"]["enum"]


def test_classification_resolves_known_aliases_and_fills_ancestors(monkeypatch, config):
    mock_model(monkeypatch, {**FULL_REPLY, "bereich": None, "kategorie": "Abgassystem", "modifikation": None})

    result = llm.extract_info(SHOP_PAGE, config, source_url=SOURCE_URL)

    assert result["bereich"] == "Antriebsstrang"
    assert result["kategorie"] == "Abgasanlage"
    assert result["modifikation"] == "Klappenauspuff"


def test_preserves_price_ranges_and_missing_legal_information(monkeypatch, config):
    page = "Ambientebeleuchtung für Golf 8. Je nach Variante 120–450 €."
    reply = {
        "name": "Ambientebeleuchtung für Golf 8",
        "bereich": "Interieur",
        "kategorie": None,
        "modifikation": "Ambientebeleuchtung",
        "beschreibung": None,
        "legalitaet": None,
        "preis": "120-450",
        "tags": ["Licht", " licht ", "Optik"],
    }
    mock_model(monkeypatch, reply)

    result = llm.extract_info(page, config, source_url="https://shop.example/ambiente")

    assert result == {
        **reply,
        "kategorie": "Innenbeleuchtung",
        "tags": ["Licht", "Optik"],
        "quelle": "shop.example",
        "quellentyp": "Shop",
        "url": "https://shop.example/ambiente",
    }


@pytest.mark.parametrize(("price", "expected"), [
    ("699,90", 699.90),
    ("699,90 EUR", 699.90),
    ("120 – 450+ pro Satz", "120-450+ pro Satz"),
])
def test_normalizes_model_price_format(monkeypatch, config, price, expected):
    reply = {**FULL_REPLY, "preis": price}
    mock_model(monkeypatch, reply)

    result = llm.extract_info(
        "Klappenauspuff für Golf 8. Je nach Variante 120–450+ EUR pro Satz.",
        config,
        source_url=SOURCE_URL,
    )

    assert result["preis"] == expected


def test_discards_legal_information_not_found_on_the_page(monkeypatch, config):
    mock_model(monkeypatch, {**FULL_REPLY, "legalitaet": "legal"})

    result = llm.extract_info(SHOP_PAGE, config, source_url=SOURCE_URL)

    assert result["legalitaet"] is None


def test_keeps_only_the_legal_statement_when_the_model_copies_page_text(monkeypatch, config):
    mock_model(monkeypatch, {**FULL_REPLY, "legalitaet": SHOP_PAGE.strip()})

    result = llm.extract_info(SHOP_PAGE, config, source_url=SOURCE_URL)

    assert result["legalitaet"] == "Laut Anbieter eintragungspflichtig."


def test_discards_copied_page_text_without_a_legal_statement(monkeypatch, config):
    page = "Ambientebeleuchtung für Golf 8. Je nach Variante 120–450 EUR."
    mock_model(monkeypatch, {**FULL_REPLY, "legalitaet": page})

    result = llm.extract_info(page, config, source_url=SOURCE_URL)

    assert result["legalitaet"] is None


@pytest.mark.parametrize("reply", [
    {key: value for key, value in FULL_REPLY.items() if key != "legalitaet"},
    {**FULL_REPLY, "url": "https://invented.example/"},
    {**FULL_REPLY, "bereich": "Unbekannter Bereich"},
    {**FULL_REPLY, "bereich": "Interieur"},
    {**FULL_REPLY, "modifikation": "unbekannter Umbau"},
    {**FULL_REPLY, "preis": True},
    {**FULL_REPLY, "preis": "450-120"},
    {**FULL_REPLY, "preis": "120 pro "},
    {**FULL_REPLY, "preis": float("inf")},
    {**FULL_REPLY, "tags": "Sound"},
    [],
])
def test_rejects_invalid_model_output(monkeypatch, config, reply):
    mock_model(monkeypatch, reply)
    with pytest.raises(llm.ExtractionError):
        llm.extract_info(SHOP_PAGE, config, source_url=SOURCE_URL)


def test_rejects_invalid_url_before_calling_model(monkeypatch, config):
    post = mock_model(monkeypatch, FULL_REPLY)
    with pytest.raises(llm.ExtractionError, match="Quell-URL"):
        llm.extract_info(SHOP_PAGE, config, source_url="/golf-8/klappenauspuff")
    post.assert_not_called()


def test_main_keeps_sqlite_compatibility(monkeypatch, config, tmp_path):
    path = tmp_path / "products.db"
    config.update(shop_source="config", shops=["https://shop.example"])
    config["database"]["path"] = str(path)
    config["report_folder"] = str(tmp_path / "reports")
    monkeypatch.setattr(main, "loadconfig", lambda: config)
    monkeypatch.setattr(database, "loadconfig", lambda: config)
    monkeypatch.setattr(main, "find_products", lambda *args, **kwargs: [
        {"url": SOURCE_URL, "text": SHOP_PAGE},
    ])
    monkeypatch.setattr(main, "load_mail_settings", lambda: None)
    mock_model(monkeypatch, FULL_REPLY)

    assert main.main([]) == 0

    stored = database.get_product_by_url(SOURCE_URL)
    assert {field: stored[field] for field in database.PRODUCT_FIELDS} == {
        **FULL_REPLY,
        "quelle": "shop.example",
        "quellentyp": "Shop",
        "url": SOURCE_URL,
    }
    assert stored["created_at"]
    assert stored["updated_at"] is None
    with closing(database.connect(path)) as connection:
        assert connection.execute("SELECT status FROM search_runs").fetchone()[0] == "succeeded"
        assert connection.execute("SELECT message_body FROM delta_reports").fetchone()[0].startswith("status,")
