"""Persist search runs and build CSV reports from classified product events."""

import csv
import io
import json
import sqlite3
from typing import Any

from agent.database import PRODUCT_FIELDS, utc_now


EMPTY_REPORT = "Keine neuen oder geänderten Produkte."
_STATUS_LABELS = {"new": "neu", "changed": "geändert"}


def start_search_run(connection: sqlite3.Connection) -> int:
    """Start a search run in an initialized database."""
    with connection:
        row = connection.execute(
            "INSERT INTO search_runs (started_at, status) VALUES (?, 'running')",
            (utc_now(),),
        )
        return row.lastrowid


def record_product_change(
    connection: sqlite3.Connection, run_id: int, product: dict[str, Any], change_type: str,
) -> None:
    """Append a classified event. The caller controls the transaction."""
    if change_type not in _STATUS_LABELS:
        raise ValueError(f"Unsupported product change type: {change_type}")
    snapshot = {field: product.get(field) for field in PRODUCT_FIELDS}
    if not isinstance(snapshot["url"], str) or not snapshot["url"].strip():
        raise ValueError("A product change requires a source URL")
    inserted = connection.execute(
        """INSERT INTO product_changes (product_id, run_id, change_type, occurred_at, snapshot_json)
           SELECT ?, id, ?, ?, ? FROM search_runs WHERE id = ? AND status = 'running'""",
        (product["id"], change_type, utc_now(), json.dumps(snapshot, ensure_ascii=False), run_id),
    )
    if inserted.rowcount != 1:
        raise ValueError(f"Search run {run_id} is not active")


def fail_search_run(connection: sqlite3.Connection, run_id: int) -> None:
    """Mark an active run as failed and leave its committed events pending."""
    with connection:
        connection.execute(
            "UPDATE search_runs SET status = 'failed', finished_at = ? WHERE id = ? AND status = 'running'",
            (utc_now(), run_id),
        )


def _csv_body(changes: list[sqlite3.Row]) -> str:
    if not changes:
        return EMPTY_REPORT

    latest = {}
    new_products = set()
    for product_id, change_type, snapshot_json in changes:
        latest[product_id] = json.loads(snapshot_json)
        if change_type == "new":
            new_products.add(product_id)

    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=("status", *PRODUCT_FIELDS))
    writer.writeheader()
    for product_id, snapshot in latest.items():
        change_type = "new" if product_id in new_products else "changed"
        tags = ", ".join(snapshot.get("tags") or [])
        writer.writerow({**snapshot, "status": _STATUS_LABELS[change_type], "tags": tags})
    return text.getvalue()


def finish_search_run(connection: sqlite3.Connection, run_id: int) -> str:
    """Finish a run and store its immutable report and event links atomically."""
    with connection:
        if not connection.in_transaction:
            connection.execute("BEGIN IMMEDIATE")
        existing = connection.execute(
            "SELECT message_body FROM delta_reports WHERE run_id = ?", (run_id,),
        ).fetchone()
        if existing is not None:
            return existing[0]

        finished_at = utc_now()
        updated = connection.execute(
            "UPDATE search_runs SET status = 'succeeded', finished_at = ? WHERE id = ? AND status = 'running'",
            (finished_at, run_id),
        )
        if updated.rowcount != 1:
            raise ValueError(f"Search run {run_id} is not active")

        changes = connection.execute(
            """SELECT product_id, change_type, snapshot_json
               FROM product_changes WHERE report_id IS NULL ORDER BY id""",
        ).fetchall()
        body = _csv_body(changes)
        report = connection.execute(
            "INSERT INTO delta_reports (run_id, created_at, message_body) VALUES (?, ?, ?)",
            (run_id, finished_at, body),
        )
        if changes:
            connection.execute(
                "UPDATE product_changes SET report_id = ? WHERE report_id IS NULL", (report.lastrowid,),
            )
        return body
