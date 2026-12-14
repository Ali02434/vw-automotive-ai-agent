import json
from contextlib import closing

import pytest

from agent import database


LEGACY_SCHEMA = """
CREATE TABLE products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    beschreibung TEXT,
    preis REAL,
    url TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT
)
"""

URL = "https://shop.example/golf-8/klappenauspuff"
CREATED = "2026-10-01T10:00:00+00:00"
CHANGED = "2026-10-02T11:00:00+00:00"


@pytest.fixture
def legacy_connection(tmp_path):
    with closing(database.connect(tmp_path / "legacy.db")) as connection:
        connection.execute(LEGACY_SCHEMA)
        connection.executemany(
            """INSERT INTO products (id, name, beschreibung, preis, url, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [
                (7, "Auspuff", "Beschreibung", 699.90, URL, CREATED, CHANGED),
                (10, "Spoiler", None, None, f"{URL}/spoiler", CREATED, None),
                (15, "Gelöscht", None, 100, f"{URL}/deleted", CREATED, None),
            ],
        )
        connection.execute("DELETE FROM products WHERE id = 15")
        connection.commit()
        yield connection


def test_migration_preserves_existing_rows_and_is_repeatable(legacy_connection):
    connection = legacy_connection
    database.init_db(connection)
    database.init_db(connection)

    assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
    assert tuple(connection.execute("SELECT preis, typeof(preis) FROM products WHERE id = 7").fetchone()) == (
        "699.9", "text",
    )
    product = database.get_product_by_id(7, connection)
    assert product == {
        "id": 7, "name": "Auspuff", "beschreibung": "Beschreibung", "preis": 699.90,
        "url": URL, "created_at": CREATED, "updated_at": CHANGED,
        "bereich": None, "kategorie": None, "modifikation": None, "legalitaet": None,
        "quelle": None, "quellentyp": None, "tags": None,
    }
    assert database.get_product_by_url(f"{URL}/spoiler", connection)["preis"] is None
    assert database.save_product({"url": URL, "preis": "699.90"}, connection) == product
    assert database.save_product({"url": f"{URL}/new"}, connection)["id"] == 16


def test_migration_rolls_back_schema_and_data_on_failure(legacy_connection, monkeypatch):
    def fail(_):
        raise RuntimeError("simulated migration failure")

    with monkeypatch.context() as patch:
        patch.setattr(database, "_normalize_preis", fail)
        with pytest.raises(RuntimeError, match="simulated migration failure"):
            database.init_db(legacy_connection)

    assert legacy_connection.execute("PRAGMA user_version").fetchone()[0] == 0
    old_columns = {row[1]: row[2] for row in legacy_connection.execute("PRAGMA table_info(products)")}
    assert old_columns["preis"] == "REAL"
    assert "bereich" not in old_columns
    assert database.get_product_by_id(7, legacy_connection)["updated_at"] == CHANGED
    database.init_db(legacy_connection)
    assert database.get_product_by_id(7, legacy_connection)["preis"] == 699.90


def test_timestamps_change_only_for_changed_content(tmp_path, monkeypatch):
    with closing(database.connect(tmp_path / "products.db")) as connection:
        times = iter((CREATED, CHANGED))
        monkeypatch.setattr(database, "_now_iso", lambda: next(times))
        first = database.save_product({
            "url": URL, "preis": "120.00-450.0+ pro Satz", "tags": ["Sound", "Ästhetik"],
            "quellentyp": "Shop",
        }, connection)
        repeat = database.save_product(
            {"url": URL, "preis": "120-450+ pro Satz", "tags": ["ästhetik", "sound"]}, connection,
        )
        changed = database.save_product({"url": URL, "legalitaet": "eintragungspflichtig"}, connection)

        assert first["created_at"] == CREATED
        assert first["updated_at"] is None
        assert first["preis"] == "120-450+ pro Satz"
        assert repeat == first
        assert changed == {**first, "legalitaet": "eintragungspflichtig", "updated_at": CHANGED}
        assert database.list_products(connection) == [changed]
        raw_tags = connection.execute("SELECT tags FROM products").fetchone()[0]
        assert json.loads(raw_tags) == changed["tags"]
