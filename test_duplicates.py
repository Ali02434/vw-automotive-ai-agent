from contextlib import closing
from unittest.mock import Mock, patch

import pytest

from agent import database, duplicates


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
