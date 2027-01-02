from contextlib import closing
from unittest.mock import Mock, patch

import pytest
import requests
from openpyxl import load_workbook

from agent import database, duplicates
from agent.excel import exportiere_datenbank


CONFIG = {"llm": {"model": "fixture"}}
MODEL = CONFIG["llm"]["model"]
EVIDENCE = {"urteil": "plausibel", "begruendung": "Gleiche Ausführung.",
            "beleg_links": "Eibach", "beleg_rechts": "Eibach", "fehlende_angabe": ""}


@pytest.fixture
def connection(tmp_path):
    with closing(database.connect(tmp_path / "products.db")) as conn:
        database.init_db(conn)
        yield conn


def offer(connection, shop, price):
    return database.save_product(
        {"name": "Eibach Pro-Kit Golf 8 E10-85-051-01-22", "preis": price,
         "url": f"https://{shop}.example/produkt", "kategorie": "abgasanlage",
         "quelle": shop},
        connection,
    )


def test_confirm_preserves_offers_and_updates_export(connection, tmp_path):
    first = offer(connection, "a", 220)
    second = offer(connection, "b", "ab 200")
    with patch.object(duplicates, "_judge", return_value=EVIDENCE) as judge:
        assert duplicates.scan(connection, CONFIG) == (1, 1)
        assert duplicates.scan(connection, CONFIG) == (0, 1)
        judge.assert_called_once()
    detail = duplicates.show(connection, 1, MODEL)
    assert detail["prices"] == [{"unit": None, "min": "200", "max": None}]
    database.save_product({"url": second["url"], "preis": 240}, connection)
    with pytest.raises(duplicates.ReviewError, match="geändert"):
        duplicates.decide(connection, 1, "confirmed", detail["version"], MODEL)
    detail = duplicates.show(connection, 1, MODEL)
    for _ in range(2):
        assert duplicates.decide(connection, 1, "confirmed", detail["version"], MODEL) == {
            "status": "confirmed"
        }
    database.save_product({"url": second["url"], "preis": 250}, connection)
    assert len(database.list_products(connection)) == 2
    assert duplicates.list_pending(connection, MODEL) == []
    book = load_workbook(exportiere_datenbank(connection, tmp_path))
    assert book["Produkte"].max_row == 2
    assert book["Angebote"].max_row == 3
    assert book["Produkte"]["P2"].value == "220 bis 250 EUR"
    assert book["Angebote"]["A3"].value == first["id"]


def test_rejection_prevents_indirect_merge(connection):
    for shop in ("a", "b", "c"):
        offer(connection, shop, 220)
    with patch.object(duplicates, "_judge", side_effect=[requests.Timeout(), *[EVIDENCE] * 3]) as judge:
        assert duplicates.scan(connection, CONFIG) == (0, 0)
        assert duplicates.scan(connection, CONFIG) == (3, 3)
        for candidate, status in ((1, "confirmed"), (2, "rejected")):
            detail = duplicates.show(connection, candidate, MODEL)
            duplicates.decide(connection, candidate, status, detail["version"], MODEL)
        detail = duplicates.show(connection, 3, MODEL)
        assert len(detail["offers"]) == 3
        with pytest.raises(duplicates.ReviewError, match="frühere Ablehnung"):
            duplicates.decide(connection, 3, "confirmed", detail["version"], MODEL)
        assert duplicates.scan(connection, CONFIG) == (0, 1)
        assert judge.call_count == 4


def test_candidate_prefilter_and_model_contract(connection):
    a = offer(connection, "a", 100)
    b = offer(connection, "b", 200)
    assert duplicates._eligible(a, {**b, "name": "Eibach Federnsatz E10-85-051-01-22"})
    assert not duplicates._eligible(a, {**b, "name": "Ambientebeleuchtung mit Fernbedienung"})
    assert not duplicates._eligible(a, {**b, "url": "https://www.a.example/andere-url"})
    response = Mock()
    response.json.return_value = {"response": '{"urteil": "plausibel", "begruendung": "gleich", '
        '"beleg_links": "Falsche Teilenummer", "beleg_rechts": "Eibach", "fehlende_angabe": ""}'}
    with patch("agent.duplicates.requests.post", return_value=response):
        with pytest.raises(ValueError, match="Prüfbeleg"):
            duplicates._judge(a, b, {"llm": {"url": "http://localhost", "model": MODEL}})


def test_scan_marks_cross_shop_candidates_without_merging(connection):
    offer(connection, "a", 220)
    offer(connection, "b", 200)
    with patch.object(duplicates, "_judge", return_value=EVIDENCE) as judge:
        assert duplicates.scan(connection, CONFIG) == (1, 1)
        assert duplicates.scan(connection, CONFIG) == (0, 1)
        judge.assert_called_once()
    candidates = duplicates.list_pending(connection, MODEL)
    assert candidates[0]["id"] == 1
    assert len(database.list_products(connection)) == 2
