"""Store product data and migrate existing SQLite databases."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import nullcontext
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from agent.classification import FIELDS as CLASSIFICATION_FIELDS, load_classification
from agent.settings import loadconfig

_SCHEMA_VERSION = 5
_NEW_FIELDS = ("bereich", "kategorie", "modifikation", "legalitaet", "quelle", "quellentyp", "tags")
PRODUCT_FIELDS = ("name", "beschreibung", "preis", "url", *_NEW_FIELDS)

_SCHEMA = """
CREATE TABLE products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    bereich TEXT,
    kategorie TEXT,
    modifikation TEXT,
    beschreibung TEXT,
    legalitaet TEXT,
    preis TEXT,
    quelle TEXT,
    quellentyp TEXT,
    tags TEXT,
    url TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT,
    UNIQUE(url)
);
"""

_REPORT_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS search_runs (
        id INTEGER PRIMARY KEY,
        started_at TEXT NOT NULL,
        finished_at TEXT,
        status TEXT NOT NULL CHECK (status IN ('running', 'succeeded', 'failed'))
    )""",
    """CREATE TABLE IF NOT EXISTS delta_reports (
        id INTEGER PRIMARY KEY,
        run_id INTEGER NOT NULL UNIQUE REFERENCES search_runs(id),
        created_at TEXT NOT NULL,
        message_body TEXT NOT NULL,
        delivery_status TEXT NOT NULL DEFAULT 'pending'
            CHECK (delivery_status IN ('pending', 'sent', 'failed')),
        sent_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS product_changes (
        id INTEGER PRIMARY KEY,
        product_id INTEGER NOT NULL REFERENCES products(id),
        run_id INTEGER NOT NULL REFERENCES search_runs(id),
        report_id INTEGER REFERENCES delta_reports(id),
        change_type TEXT NOT NULL CHECK (change_type IN ('new', 'changed')),
        occurred_at TEXT NOT NULL,
        snapshot_json TEXT NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS product_changes_pending ON product_changes(id) WHERE report_id IS NULL",
)

_DUPLICATE_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS duplicate_candidates (
        id INTEGER PRIMARY KEY,
        left_id INTEGER NOT NULL REFERENCES products(id),
        right_id INTEGER NOT NULL REFERENCES products(id),
        identity TEXT NOT NULL,
        verdict TEXT NOT NULL CHECK(verdict IN ('plausibel', 'unsicher', 'verschieden')),
        evidence TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending', 'confirmed', 'rejected', 'resolved', 'dismissed')),
        decided_at TEXT,
        UNIQUE(left_id, right_id),
        CHECK(left_id < right_id)
    )""",
    """CREATE TABLE IF NOT EXISTS product_groups (
        id INTEGER PRIMARY KEY REFERENCES products(id),
        updated_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS product_group_members (
        product_id INTEGER PRIMARY KEY REFERENCES products(id),
        group_id INTEGER NOT NULL REFERENCES product_groups(id)
    )""",
    "CREATE INDEX IF NOT EXISTS product_group_members_group ON product_group_members(group_id)",
)

_AMOUNT = r"[0-9]+(?:\.[0-9]+)?"
_PRICE_AMOUNT = re.compile(_AMOUNT)
_PRICE_EXPRESSION = re.compile(rf"(?:{_AMOUNT}-{_AMOUNT}\+?|(?:ab |bis ){_AMOUNT}|{_AMOUNT}\+)")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _decimal_text(value: Decimal) -> str:
    if not value.is_finite() or abs(value.adjusted()) > 400:
        return str(value)
    if value.is_zero():
        return "0"
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _normalize_preis(value: Any) -> str | None:
    """Store equivalent EUR amounts and ranges as the same text."""
    if isinstance(value, bool):
        value = int(value)
    text = "" if value is None else str(value).strip()
    try:
        return _decimal_text(Decimal(text))
    except InvalidOperation:
        pass

    amount, separator, unit = text.partition(" pro ")
    if separator and not unit:
        return None
    if _PRICE_EXPRESSION.fullmatch(amount) or (unit and _PRICE_AMOUNT.fullmatch(amount)):
        canonical = _PRICE_AMOUNT.sub(lambda match: _decimal_text(Decimal(match[0])), amount)
        return f"{canonical}{separator}{unit}"
    return None


def _encode_tags(tags: list[str] | None) -> str | None:
    if tags is None:
        return None
    labels = {}
    if not isinstance(tags, list):
        raise ValueError("tags must be a list of strings or None")
    for tag in tags:
        if not isinstance(tag, str) or not tag.strip():
            raise ValueError("tags must contain non-empty strings")
        label = tag.strip()
        labels.setdefault(label.casefold(), label)
    return json.dumps([labels[key] for key in sorted(labels)], ensure_ascii=False)


def _read_product(row: sqlite3.Row) -> dict[str, Any]:
    product = dict(row)
    product.update(load_classification().labels(product))
    price = product["preis"]
    if isinstance(price, str):
        try:
            product["preis"] = float(price)
        except ValueError:
            pass
    if product.get("tags") is not None:
        product["tags"] = json.loads(product["tags"])
    return product


def get_db_path(config: dict[str, Any] | None = None) -> Path:
    cfg = config if config is not None else loadconfig()
    relative = cfg.get("database", {}).get("path", "data/products.db")
    path = Path(relative)
    if not path.is_absolute():
        path = _project_root() / path
    return path


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(conn: sqlite3.Connection | None = None) -> sqlite3.Connection:
    """Initialize or migrate the schema and return an open connection."""
    own = conn is None
    connection = connect() if own else conn
    assert connection is not None
    try:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version != _SCHEMA_VERSION:
            with connection:
                if not connection.in_transaction:
                    connection.execute("BEGIN IMMEDIATE")
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                if not 0 <= version <= _SCHEMA_VERSION:
                    raise sqlite3.DatabaseError(f"Unsupported database schema version: {version}")
                if version == 0:
                    _migrate_products(connection)
                if version < 3:
                    _migrate_classification(connection)
                if version < 4:
                    for statement in _REPORT_SCHEMA:
                        connection.execute(statement)
                if version < 5:
                    for statement in _DUPLICATE_SCHEMA:
                        connection.execute(statement)
                if version < _SCHEMA_VERSION:
                    connection.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")
        return connection
    except Exception:
        if own:
            connection.close()
        raise


def _migrate_products(connection: sqlite3.Connection) -> None:
    exists = connection.execute(
        "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'products'"
    ).fetchone()
    if not exists:
        connection.execute(_SCHEMA)
        return

    for field in _NEW_FIELDS:
        connection.execute(f"ALTER TABLE products ADD COLUMN {field} TEXT")
    connection.execute("ALTER TABLE products ADD COLUMN preis_text TEXT")
    prices = connection.execute("SELECT id, preis FROM products WHERE preis IS NOT NULL").fetchall()
    connection.executemany(
        "UPDATE products SET preis_text = ? WHERE id = ?",
        ((_normalize_preis(price), product_id) for product_id, price in prices),
    )
    connection.execute("ALTER TABLE products DROP COLUMN preis")
    connection.execute("ALTER TABLE products RENAME COLUMN preis_text TO preis")


def _migrate_classification(connection: sqlite3.Connection) -> None:
    classification = load_classification()
    rows = connection.execute(
        """SELECT id, bereich, kategorie, modifikation FROM products
           WHERE bereich IS NOT NULL OR kategorie IS NOT NULL OR modifikation IS NOT NULL""",
    ).fetchall()
    for product_id, *values in rows:
        fields = dict(zip(CLASSIFICATION_FIELDS, values))
        try:
            codes = classification.normalize(fields)
        except ValueError:
            # Keep unrecognized legacy text until this product has a valid classification.
            continue
        if codes != fields:
            connection.execute(
                "UPDATE products SET bereich = ?, kategorie = ?, modifikation = ? WHERE id = ?",
                (*codes.values(), product_id),
            )


def _normalize_product(data: dict[str, Any]) -> dict[str, Any]:
    row = {key: data[key] for key in PRODUCT_FIELDS if key in data}
    url = row.get("url")
    if not isinstance(url, str) or not url.strip():
        raise ValueError("url is required")
    if "preis" in row:
        row["preis"] = _normalize_preis(row["preis"])
    if "tags" in row:
        row["tags"] = _encode_tags(row["tags"])
    return row


def _has_changed(field: str, previous: Any, value: Any) -> bool:
    if field == "tags" and previous is not None and value is not None:
        return previous.casefold() != value.casefold()
    return previous != value


def save_product(
    data: dict[str, Any], conn: sqlite3.Connection | None = None
) -> dict[str, Any]:
    """Insert or update supplied fields, joining a caller's active transaction."""
    own = conn is None
    connection = init_db(conn)
    try:
        product = _normalize_product(data)
        url = product["url"]
        transaction = nullcontext() if connection.in_transaction else connection
        with transaction:
            if not connection.in_transaction:
                connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute("SELECT * FROM products WHERE url = ?", (url,)).fetchone()
            if product.keys() & CLASSIFICATION_FIELDS:
                fields = {field: product.get(field, existing[field] if existing else None)
                          for field in CLASSIFICATION_FIELDS}
                product.update(load_classification().normalize(fields))
            if existing is None:
                columns = ", ".join(product)
                placeholders = ", ".join("?" for _ in product)
                connection.execute(
                    f"INSERT INTO products ({columns}, created_at) VALUES ({placeholders}, ?)",
                    (*product.values(), utc_now()),
                )
            else:
                changes = {
                    key: value for key, value in product.items()
                    if key != "url" and _has_changed(key, existing[key], value)
                }
                if not changes:
                    return _read_product(existing)
                assignments = ", ".join(f"{key} = ?" for key in changes)
                connection.execute(
                    f"UPDATE products SET {assignments}, updated_at = ? WHERE url = ?",
                    (*changes.values(), utc_now(), url),
                )
            row = connection.execute("SELECT * FROM products WHERE url = ?", (url,)).fetchone()
            if existing is not None:
                connection.execute(
                    """UPDATE product_groups SET updated_at = ? WHERE id =
                       (SELECT group_id FROM product_group_members WHERE product_id = ?)""",
                    (row["updated_at"], row["id"]),
                )
            return _read_product(row)
    finally:
        if own:
            connection.close()


def get_product_by_url(
    url: str, conn: sqlite3.Connection | None = None
) -> dict[str, Any] | None:
    own = conn is None
    connection = init_db() if own else conn
    assert connection is not None
    try:
        row = connection.execute(
            "SELECT * FROM products WHERE url = ?", (url,)
        ).fetchone()
        return _read_product(row) if row else None
    finally:
        if own:
            connection.close()


def get_product_by_id(
    product_id: int, conn: sqlite3.Connection | None = None
) -> dict[str, Any] | None:
    own = conn is None
    connection = init_db() if own else conn
    assert connection is not None
    try:
        row = connection.execute(
            "SELECT * FROM products WHERE id = ?", (product_id,)
        ).fetchone()
        return _read_product(row) if row else None
    finally:
        if own:
            connection.close()


def list_products(conn: sqlite3.Connection | None = None) -> list[dict[str, Any]]:
    own = conn is None
    connection = init_db() if own else conn
    assert connection is not None
    try:
        rows = connection.execute(
            "SELECT * FROM products ORDER BY id ASC"
        ).fetchall()
        return [_read_product(row) for row in rows]
    finally:
        if own:
            connection.close()
