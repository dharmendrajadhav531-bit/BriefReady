"""Project-specific WhatsApp-style messaging model with attachments and read receipts."""

from __future__ import annotations

from typing import Any

from database.db import get_db
from services.localization import format_ist_date


def get_or_create_conversation(
    *,
    client_id: int,
    freelancer_id: int,
    customization_request_id: int | None = None,
    project_id: int | None = None,
    subject: str = "Project conversation",
) -> dict[str, Any]:
    conn = get_db()
    row = None
    if project_id is not None:
        row = conn.execute(
            """
            SELECT * FROM conversations
            WHERE project_id = ? AND client_id = ? AND freelancer_id = ?
            ORDER BY id ASC LIMIT 1
            """,
            (int(project_id), int(client_id), int(freelancer_id)),
        ).fetchone()
    if row is None and customization_request_id is not None:
        row = conn.execute(
            """
            SELECT * FROM conversations
            WHERE customization_request_id = ? AND client_id = ? AND freelancer_id = ?
            ORDER BY id ASC LIMIT 1
            """,
            (int(customization_request_id), int(client_id), int(freelancer_id)),
        ).fetchone()
        if row is not None and project_id is not None and row["project_id"] is None:
            conn.execute(
                "UPDATE conversations SET project_id = ?, updated_at = datetime('now') WHERE id = ?",
                (int(project_id), int(row["id"])),
            )
            conn.commit()
    if row is None:
        cursor = conn.execute(
            """
            INSERT INTO conversations (
                customization_request_id, project_id, client_id, freelancer_id, subject
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                int(customization_request_id) if customization_request_id else None,
                int(project_id) if project_id else None,
                int(client_id),
                int(freelancer_id),
                (subject or "Project conversation")[:160],
            ),
        )
        conn.commit()
        conv_id = int(cursor.lastrowid)
    else:
        conv_id = int(row["id"])
    return get_conversation_by_id(conv_id)  # type: ignore[return-value]


def get_conversation_by_id(conversation_id: int) -> dict[str, Any] | None:
    conn = get_db()
    row = conn.execute(
        """
        SELECT
            c.*,
            cu.full_name AS client_name,
            cu.email AS client_email,
            fu.full_name AS freelancer_name,
            fu.email AS freelancer_email,
            d.title AS design_title,
            cr.status AS request_status,
            p.status AS project_status,
            p.title AS project_title
        FROM conversations c
        INNER JOIN users cu ON cu.id = c.client_id
        INNER JOIN users fu ON fu.id = c.freelancer_id
        LEFT JOIN customization_requests cr ON cr.id = c.customization_request_id
        LEFT JOIN designs d ON d.id = cr.design_id
        LEFT JOIN projects p ON p.id = c.project_id
        WHERE c.id = ?
        """,
        (int(conversation_id),),
    ).fetchone()
    return dict(row) if row is not None else None


def user_can_access_conversation(conversation: dict[str, Any] | None, user_id: int) -> bool:
    if conversation is None:
        return False
    return int(user_id) in (int(conversation["client_id"]), int(conversation["freelancer_id"]))


def list_conversations_for_user(user_id: int, search: str = "") -> list[dict[str, Any]]:
    conn = get_db()
    params: list[Any] = [int(user_id), int(user_id), int(user_id)]
    search_clause = ""
    if search.strip():
        like = f"%{search.strip()}%"
        search_clause = (
            " AND (c.subject LIKE ? OR cu.full_name LIKE ? OR fu.full_name LIKE ? "
            "OR COALESCE(d.title, '') LIKE ? OR COALESCE(p.title, '') LIKE ?)"
        )
        params.extend([like, like, like, like, like])

    rows = conn.execute(
        f"""
        SELECT
            c.*,
            cu.full_name AS client_name,
            fu.full_name AS freelancer_name,
            d.title AS design_title,
            p.title AS project_title,
            (
                SELECT cm.body
                FROM conversation_messages cm
                WHERE cm.conversation_id = c.id
                ORDER BY cm.id DESC LIMIT 1
            ) AS last_message_body,
            (
                SELECT cm.message_type
                FROM conversation_messages cm
                WHERE cm.conversation_id = c.id
                ORDER BY cm.id DESC LIMIT 1
            ) AS last_message_type,
            (
                SELECT cm.created_at
                FROM conversation_messages cm
                WHERE cm.conversation_id = c.id
                ORDER BY cm.id DESC LIMIT 1
            ) AS last_message_at,
            (
                SELECT COUNT(*)
                FROM conversation_messages cm
                WHERE cm.conversation_id = c.id
                  AND cm.sender_id != ?
                  AND cm.read_at IS NULL
            ) AS unread_count
        FROM conversations c
        INNER JOIN users cu ON cu.id = c.client_id
        INNER JOIN users fu ON fu.id = c.freelancer_id
        LEFT JOIN customization_requests cr ON cr.id = c.customization_request_id
        LEFT JOIN designs d ON d.id = cr.design_id
        LEFT JOIN projects p ON p.id = c.project_id
        WHERE (c.client_id = ? OR c.freelancer_id = ?) {search_clause}
        ORDER BY COALESCE(last_message_at, c.updated_at) DESC, c.id DESC
        """,
        params,
    ).fetchall()
    return [dict(r) for r in rows]


def count_total_unread_messages(user_id: int | None) -> int:
    if user_id is None:
        return 0
    conn = get_db()
    row = conn.execute(
        """
        SELECT COUNT(*) AS total
        FROM conversation_messages cm
        INNER JOIN conversations c ON c.id = cm.conversation_id
        WHERE (c.client_id = ? OR c.freelancer_id = ?)
          AND cm.sender_id != ?
          AND cm.read_at IS NULL
        """,
        (int(user_id), int(user_id), int(user_id)),
    ).fetchone()
    return int(row["total"]) if row else 0


def list_messages(
    conversation_id: int,
    *,
    limit: int = 40,
    before_id: int | None = None,
    after_id: int | None = None,
) -> tuple[list[dict[str, Any]], bool]:
    """Return paginated messages with attached file metadata and has_more flag."""
    conn = get_db()
    lim = max(1, min(int(limit), 100))

    if after_id is not None:
        rows = conn.execute(
            """
            SELECT cm.*, u.full_name AS sender_name, u.role AS sender_role
            FROM conversation_messages cm
            INNER JOIN users u ON u.id = cm.sender_id
            WHERE cm.conversation_id = ? AND cm.id > ?
            ORDER BY cm.id ASC
            LIMIT ?
            """,
            (int(conversation_id), int(after_id), lim),
        ).fetchall()
        has_more = False
    elif before_id is not None:
        rows = conn.execute(
            """
            SELECT cm.*, u.full_name AS sender_name, u.role AS sender_role
            FROM conversation_messages cm
            INNER JOIN users u ON u.id = cm.sender_id
            WHERE cm.conversation_id = ? AND cm.id < ?
            ORDER BY cm.id DESC
            LIMIT ?
            """,
            (int(conversation_id), int(before_id), lim + 1),
        ).fetchall()
        has_more = len(rows) > lim
        rows = list(reversed(rows[:lim]))
    else:
        rows = conn.execute(
            """
            SELECT cm.*, u.full_name AS sender_name, u.role AS sender_role
            FROM conversation_messages cm
            INNER JOIN users u ON u.id = cm.sender_id
            WHERE cm.conversation_id = ?
            ORDER BY cm.id DESC
            LIMIT ?
            """,
            (int(conversation_id), lim + 1),
        ).fetchall()
        has_more = len(rows) > lim
        rows = list(reversed(rows[:lim]))

    messages = [dict(r) for r in rows]
    if messages:
        msg_ids = [int(m["id"]) for m in messages]
        placeholders = ",".join("?" for _ in msg_ids)
        att_rows = conn.execute(
            f"""
            SELECT id, message_id, original_filename, mime_type, size_bytes, is_image, created_at
            FROM message_attachments
            WHERE message_id IN ({placeholders})
            ORDER BY id ASC
            """,
            msg_ids,
        ).fetchall()
        by_msg: dict[int, list[dict[str, Any]]] = {}
        for att in att_rows:
            d = dict(att)
            d["is_image"] = bool(d["is_image"])
            by_msg.setdefault(int(d["message_id"]), []).append(d)
        for m in messages:
            m["attachments"] = by_msg.get(int(m["id"]), [])
            m["created_date"] = format_ist_date(m["created_at"])
    return messages, has_more


def send_conversation_message(
    conversation_id: int,
    sender_id: int,
    body: str,
    attachment_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    text = (body or "").strip()
    if not text and attachment_meta is None:
        raise ValueError("Enter a message or attach a supported file.")
    if len(text) > 4000:
        raise ValueError("Messages must be 4,000 characters or fewer.")

    msg_type = "attachment" if attachment_meta and not text else "text"
    conn = get_db()
    cursor = conn.execute(
        """
        INSERT INTO conversation_messages (conversation_id, sender_id, body, message_type, delivered_at)
        VALUES (?, ?, ?, ?, datetime('now'))
        """,
        (int(conversation_id), int(sender_id), text, msg_type),
    )
    msg_id = int(cursor.lastrowid)

    attachments: list[dict[str, Any]] = []
    if attachment_meta:
        att_cur = conn.execute(
            """
            INSERT INTO message_attachments (
                message_id, conversation_id, uploader_id,
                original_filename, stored_filename, mime_type, size_bytes, is_image
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                msg_id,
                int(conversation_id),
                int(sender_id),
                attachment_meta["original_filename"],
                attachment_meta["stored_filename"],
                attachment_meta["mime_type"],
                int(attachment_meta["size_bytes"]),
                1 if attachment_meta["is_image"] else 0,
            ),
        )
        attachments.append(
            {
                "id": int(att_cur.lastrowid),
                "message_id": msg_id,
                "original_filename": attachment_meta["original_filename"],
                "mime_type": attachment_meta["mime_type"],
                "size_bytes": int(attachment_meta["size_bytes"]),
                "is_image": bool(attachment_meta["is_image"]),
            }
        )

    conn.execute(
        "UPDATE conversations SET updated_at = datetime('now') WHERE id = ?",
        (int(conversation_id),),
    )
    conn.commit()

    row = conn.execute(
        """
        SELECT cm.*, u.full_name AS sender_name, u.role AS sender_role
        FROM conversation_messages cm
        INNER JOIN users u ON u.id = cm.sender_id
        WHERE cm.id = ?
        """,
        (msg_id,),
    ).fetchone()
    result = dict(row)
    result["attachments"] = attachments
    result["created_date"] = format_ist_date(result["created_at"])
    return result


def mark_conversation_read(conversation_id: int, reader_id: int) -> int:
    conn = get_db()
    cursor = conn.execute(
        """
        UPDATE conversation_messages
        SET read_at = datetime('now')
        WHERE conversation_id = ?
          AND sender_id != ?
          AND read_at IS NULL
        """,
        (int(conversation_id), int(reader_id)),
    )
    conn.commit()
    return int(cursor.rowcount)


def get_attachment_for_user(attachment_id: int, user_id: int) -> dict[str, Any] | None:
    """Fetch attachment metadata only if user participates in its conversation."""
    conn = get_db()
    row = conn.execute(
        """
        SELECT
            ma.*,
            c.client_id,
            c.freelancer_id
        FROM message_attachments ma
        INNER JOIN conversations c ON c.id = ma.conversation_id
        WHERE ma.id = ?
        """,
        (int(attachment_id),),
    ).fetchone()
    if row is None:
        return None
    if int(user_id) not in (int(row["client_id"]), int(row["freelancer_id"])):
        return None
    return dict(row)
