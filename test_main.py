from contextlib import closing

from agent.database import connect, init_db
from agent.report import finish_search_run, start_search_run
from main import speichere_produkt

URL = "https://shop.example/produkt/spoiler"


def test_neu_unveraendert_geaendert(tmp_path):
    with closing(connect(tmp_path / "test.db")) as connection:
        init_db(connection)

        # 1. Lauf: Produkt ist neu
        run1 = start_search_run(connection)
        assert speichere_produkt({"url": URL, "name": "Heckspoiler", "preis": 100}, connection, run1) == "new"
        assert "neu" in finish_search_run(connection, run1)

        # 2. Lauf: gleiches Produkt, nichts geändert
        run2 = start_search_run(connection)
        assert speichere_produkt({"url": URL, "name": "Heckspoiler", "preis": 100}, connection, run2) is None
        assert finish_search_run(connection, run2) == "Keine neuen oder geänderten Produkte."

        # 3. Lauf: Preis geändert
        run3 = start_search_run(connection)
        assert speichere_produkt({"url": URL, "name": "Heckspoiler", "preis": 90}, connection, run3) == "changed"
        assert "geändert" in finish_search_run(connection, run3)

def test_gleiches_produkt_andere_url(tmp_path):
    with closing(connect(tmp_path / "test.db")) as connection:
        init_db(connection)
        run = start_search_run(connection)
        produkt = {"url": URL, "name": "Heckspoiler", "preis": 100, "quelle": "shop.example"}
        assert speichere_produkt(produkt, connection, run) == "new"
        variante = dict(produkt, url=URL + "-variante")
        assert speichere_produkt(variante, connection, run) == "duplikat"