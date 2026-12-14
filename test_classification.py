from contextlib import closing
from copy import deepcopy

import pytest
import yaml

from agent import database
from agent.classification import load_classification


def test_title_hint_requires_a_unique_modification_in_the_selected_category():
    classification = load_classification()
    assert classification.named_modification("Klappenauspuff für Golf 8", "abgasanlage") == "klappenauspuff"
    assert classification.named_modification("Klappenauspuff oder Sportauspuff", "abgasanlage") is None
    assert classification.named_modification("Klappenauspuff für Golf 8", "fahrwerk") is None


def test_catalog_extension_adds_options_from_all_three_levels(tmp_path, monkeypatch):
    catalog = deepcopy(load_classification().catalog)
    catalog["bereich"]["test_bereich"] = {"label": "Testbereich"}
    catalog["kategorie"]["test_kategorie"] = {"label": "Testkategorie", "parent": "test_bereich"}
    catalog["modifikation"]["test_modifikation"] = {
        "label": "Testmodifikation", "parent": "test_kategorie", "aliases": ["Testumbau"],
    }
    path = tmp_path / "classification.yaml"
    path.write_text(yaml.safe_dump(catalog), encoding="utf-8")
    monkeypatch.setattr(database, "load_classification", lambda: load_classification(path))

    with closing(database.connect(tmp_path / "products.db")) as conn:
        row = database.save_product({"url": "https://test.example/neu", "modifikation": "Testumbau"}, conn)
        assert row["bereich"] == "Testbereich"
        assert row["kategorie"] == "Testkategorie"
        assert row["modifikation"] == "Testmodifikation"
        assert tuple(conn.execute("SELECT bereich, kategorie, modifikation FROM products").fetchone()) == (
            "test_bereich", "test_kategorie", "test_modifikation",
        )


def test_known_synonyms_do_not_change_stored_product(tmp_path):
    with closing(database.connect(tmp_path / "products.db")) as conn:
        url = "https://test.example/klappenauspuff"
        created = database.save_product({"url": url, "kategorie": "Abgasanlage", "modifikation": "Klappenauspuff"}, conn)
        resaved = database.save_product({"url": url, "kategorie": "  ABGASSYSTEM  "}, conn)
        assert resaved == created
        assert resaved["updated_at"] is None
        with pytest.raises(ValueError, match="passt nicht"):
            database.save_product({"url": url, "bereich": "Interieur"}, conn)
        assert database.get_product_by_url(url, conn) == created


def test_migration_normalizes_known_values_and_preserves_unmapped_legacy_data(tmp_path):
    with closing(database.connect(tmp_path / "legacy.db")) as conn:
        with conn:
            conn.execute(database._SCHEMA)
            conn.execute("PRAGMA user_version = 1")
            conn.executemany(
                """INSERT INTO products (id, url, bereich, kategorie, modifikation, created_at, updated_at)
                   VALUES (?, ?, 'Antriebsstrang', ?, ?, '2026-10-01', '2026-10-02')""",
                [(7, "https://test.example/alias", "Abgassystem", "Klappenauspuff"),
                 (8, "https://test.example/bestand", "Sonderanfertigung", "Historische Bezeichnung")],
            )

        database.init_db(conn)

        assert conn.execute("PRAGMA user_version").fetchone()[0] == 3
        assert tuple(conn.execute(
            "SELECT kategorie, modifikation, created_at, updated_at FROM products WHERE id = 7"
        ).fetchone()) == ("abgasanlage", "klappenauspuff", "2026-10-01", "2026-10-02")
        assert database.get_product_by_id(7, conn)["kategorie"] == "Abgasanlage"
        assert database.get_product_by_id(8, conn)["kategorie"] == "Sonderanfertigung"
        assert database.get_product_by_id(8, conn)["modifikation"] == "Historische Bezeichnung"
