import csv
import io
import sqlite3
from contextlib import closing

import pytest

import main
from agent import database, report


@pytest.fixture
def connection(tmp_path):
    with closing(database.connect(tmp_path / "products.db")) as conn:
        database.init_db(conn)
        yield conn


@pytest.mark.parametrize("previous_version", [1, 3])
def test_migrates_report_schema_without_creating_baseline_changes(tmp_path, previous_version):
    with closing(database.connect(tmp_path / "legacy.db")) as conn:
        with conn:
            conn.execute(database._SCHEMA)
            conn.execute(f"PRAGMA user_version = {previous_version}")
            conn.execute(
                "INSERT INTO products (id, name, url, created_at) VALUES (7, 'Bestand', ?, ?)",
                ("https://test.example/bestand", "2026-10-01T10:00:00+00:00"),
            )

        database.init_db(conn)
        database.init_db(conn)

        assert conn.execute("PRAGMA user_version").fetchone()[0] == 4
        assert database.get_product_by_id(7, conn)["name"] == "Bestand"
        assert conn.execute("SELECT COUNT(*) FROM product_changes").fetchone()[0] == 0
        assert report.finish_search_run(conn, report.start_search_run(conn)) == report.EMPTY_REPORT


def test_migration_preserves_reports_from_local_preview(connection):
    run_id = report.start_search_run(connection)
    assert report.finish_search_run(connection, run_id) == report.EMPTY_REPORT
    with connection:
        connection.execute("PRAGMA user_version = 3")

    database.init_db(connection)

    assert connection.execute("PRAGMA user_version").fetchone()[0] == 4
    assert report.finish_search_run(connection, run_id) == report.EMPTY_REPORT
    assert connection.execute("SELECT COUNT(*) FROM delta_reports").fetchone()[0] == 1


def test_reports_explicit_events_as_csv_and_reports_empty_on_repeat(connection):
    changed = database.save_product({"url": "https://test.example/bestand", "preis": 500}, connection)
    database.save_product({"url": "https://test.example/unveraendert", "preis": 125}, connection)
    run_id = report.start_search_run(connection)
    description = 'Variante „Sport“, mit Zusatz "Plus"\nLieferung als Satz'
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        changed = database.save_product({"url": changed["url"], "preis": 525}, connection)
        report.record_product_change(connection, run_id, changed, "changed")
        new = database.save_product({"url": "https://test.example/neu", "beschreibung": description,
                                     "tags": ["Optik", "Licht"]}, connection)
        report.record_product_change(connection, run_id, new, "new")

    body = report.finish_search_run(connection, run_id)
    rows = list(csv.DictReader(io.StringIO(body, newline="")))
    assert [(row["status"], row["url"]) for row in rows] == [
        ("geändert", changed["url"]), ("neu", new["url"]),
    ]
    assert rows[0]["preis"] == "525.0"
    assert rows[1]["beschreibung"] == description
    assert rows[1]["tags"] == "Licht, Optik"
    assert report.finish_search_run(connection, run_id) == body
    assert report.finish_search_run(connection, report.start_search_run(connection)) == report.EMPTY_REPORT
    assert connection.execute("SELECT COUNT(*) FROM delta_reports").fetchone()[0] == 2


def test_carries_failed_run_events_and_uses_latest_snapshot(connection):
    product = database.save_product({"url": "https://test.example/neu", "preis": 200}, connection)
    failed = report.start_search_run(connection)
    with connection:
        report.record_product_change(connection, failed, product, "new")
    report.fail_search_run(connection, failed)
    assert connection.execute("SELECT status FROM search_runs WHERE id = ?", (failed,)).fetchone()[0] == "failed"
    assert connection.execute("SELECT COUNT(*) FROM delta_reports").fetchone()[0] == 0

    next_run = report.start_search_run(connection)
    with connection:
        report.record_product_change(connection, next_run, {**product, "preis": 250}, "changed")
    database.save_product({"url": product["url"], "preis": 270}, connection)

    body = report.finish_search_run(connection, next_run)
    [row] = csv.DictReader(io.StringIO(body))
    assert row["status"] == "neu"
    assert row["preis"] == "250"
    report_row = connection.execute("SELECT id, message_body, delivery_status FROM delta_reports").fetchone()
    assert report_row["message_body"] == body
    assert report_row["delivery_status"] == "pending"
    assert {row[0] for row in connection.execute("SELECT report_id FROM product_changes")} == {report_row["id"]}


def test_rolls_back_report_when_linking_events_fails(connection):
    product = database.save_product({"url": "https://test.example/neu"}, connection)
    run_id = report.start_search_run(connection)
    with connection:
        report.record_product_change(connection, run_id, product, "new")
        connection.execute("""CREATE TRIGGER reject_report_links
            BEFORE UPDATE OF report_id ON product_changes
            BEGIN SELECT RAISE(ABORT, 'simulated report failure'); END""")

    with pytest.raises(sqlite3.IntegrityError, match="simulated report failure"):
        report.finish_search_run(connection, run_id)

    assert connection.execute("SELECT status FROM search_runs").fetchone()[0] == "running"
    assert connection.execute("SELECT report_id FROM product_changes").fetchone()[0] is None
    assert connection.execute("SELECT COUNT(*) FROM delta_reports").fetchone()[0] == 0
    connection.execute("DROP TRIGGER reject_report_links")
    assert product["url"] in report.finish_search_run(connection, run_id)


def test_product_and_classified_event_can_rollback_together(connection):
    run_id = report.start_search_run(connection)
    url = "https://test.example/rollback"
    with pytest.raises(ValueError, match="Unsupported product change type"):
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            product = database.save_product({"url": url}, connection)
            report.record_product_change(connection, run_id, product, "invalid")

    assert database.get_product_by_url(url, connection) is None
    assert report.finish_search_run(connection, run_id) == report.EMPTY_REPORT


def test_interrupted_search_marks_run_failed_without_report(monkeypatch, tmp_path):
    db_path = tmp_path / "products.db"
    config = {"database": {"path": str(db_path)}, "shop_source": "config",
              "shops": ["https://test.example"], "limit": 1}
    monkeypatch.setattr(main, "loadconfig", lambda: config)

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(main, "find_products", interrupt)
    monkeypatch.setattr(main, "send_delta_report", lambda *args: pytest.fail("Failed runs must not send mail"))
    with pytest.raises(KeyboardInterrupt):
        main.main([])

    with closing(database.connect(db_path)) as connection:
        assert connection.execute("SELECT status FROM search_runs").fetchone()[0] == "failed"
        assert connection.execute("SELECT COUNT(*) FROM delta_reports").fetchone()[0] == 0
