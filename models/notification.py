"""Persistent user notifications model."""

from __future__ import annotations

from typing import Any

from database.db import get_db

NOTIFICATION_EVENTS = (
    "new_request",
    "new_message",
    "new_quotation",
    "quotation_revised",
    "quotation_accepted",
    "quotation_declined",
    "requirement_approval",
    "scope_change",
    "project_update",
)


def create_notification(
    user_id: int | None,
    event_type: str,
    title: str,
    body: str = "",
    link_url: str = "",
) -> int | None:
    """Persist a notification for a specific user (no-op for guest None user)."""
    if user_id is None:
        return None
    conn = get_db()
    cursor = conn.execute(
        """
        INSERT INTO notifications (user_id, event_type, title, body, link_url)
        VALUES (?, ?, ?, ?, ?)
        """,
        (int(user_id), event_type[:64], title[:180], body[:600], link_url[:300]),
    )
    conn.commit()
    return int(cursor.lastrowid)


def count_unread_notifications(user_id: int | None) -> int:
    if user_id is None:
        return 0
    conn = get_db()
    row = conn.execute(
        "SELECT COUNT(*) AS total FROM notifications WHERE user_id = ? AND is_read = 0",
        (int(user_id),),
    ).fetchone()
    return int(row["total"]) if row else 0


def list_notifications(user_id: int, limit: int = 50, unread_only: bool = False) -> list[dict[str, Any]]:
    conn = get_db()
    clause = "WHERE user_id = ?"
    params: list[Any] = [int(user_id)]
    if unread_only:
        clause += " AND is_read = 0"
    params.append(max(1, min(int(limit), 200)))
    rows = conn.execute(
        f"""
        SELECT id, user_id, event_type, title, body, link_url, is_read, read_at, created_at
        FROM notifications
        {clause}
        ORDER BY is_read ASC, created_at DESC, id DESC
        LIMIT ?
        """,
        params,
    ).fetchall()
    result: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["is_read"] = bool(item["is_read"])
        result.append(item)
    return result


def mark_notification_read(notification_id: int, user_id: int) -> bool:
    conn = get_db()
    cursor = conn.execute(
        """
        UPDATE notifications
        SET is_read = 1, read_at = datetime('now')
        WHERE id = ? AND user_id = ? AND is_read = 0
        """,
        (int(notification_id), int(user_id)),
    )
    conn.commit()
    return cursor.rowcount > 0


def mark_all_notifications_read(user_id: int) -> int:
    conn = get_db()
    cursor = conn.execute(
        """
        UPDATE notifications
        SET is_read = 1, read_at = datetime('now')
        WHERE user_id = ? AND is_read = 0
        """,
        (int(user_id),),
    )
    conn.commit()
    return int(cursor.rowcount)
