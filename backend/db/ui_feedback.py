"""Voluntary UI reports. No link to a teacher, class, group, session or activity."""

from __future__ import annotations

from datetime import UTC, datetime

from db.firestore import query_documents, transact_document

COLLECTION = "ui_feedback"
REVIEW_LIMIT = 200


def save_report(report_id: str, fields: dict) -> bool:
    """A lost HTTP acknowledgement may be retried, but never overwrite another vote."""
    timestamp = datetime.now(UTC).replace(second=0, microsecond=0).isoformat()

    def create_once(current: dict | None) -> tuple[dict | None, bool]:
        if current is None:
            return {**fields, "submittedAt": timestamp}, True
        return None, all(current.get(key) == value for key, value in fields.items())

    return transact_document(COLLECTION, report_id, create_once)


def recent_reports() -> list[dict]:
    return query_documents(COLLECTION, order_by="submittedAt", limit=REVIEW_LIMIT)
