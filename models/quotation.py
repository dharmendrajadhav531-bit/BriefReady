"""Versioned quotation management helpers (Stage 4).

Pricing & ownership invariants:
- Only the freelancer assigned to the customization request can create/update a quotation.
- Clients can never modify quotation amounts; they can only accept or decline the latest
  pending quotation attached to their own customization request.
- Previous quotations are preserved as 'superseded' whenever a freelancer submits an update.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from database.db import get_db


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    data = dict(row)
    if "is_latest" in data:
        data["is_latest"] = bool(data["is_latest"])
    return data


def create_quotation(
    customization_request_id: int,
    freelancer_id: int,
    price: float,
    currency: str,
    delivery_days: int,
    work_scope: str,
    included_deliverables: str = "",
    exclusions: str = "",
    additional_notes: str = "",
) -> dict[str, Any]:
    """Create a new quotation version and supersede any prior pending quote."""
    conn = get_db()

    req_row = conn.execute(
        "SELECT id, freelancer_id FROM customization_requests WHERE id = ?",
        (int(customization_request_id),),
    ).fetchone()
    if req_row is None:
        raise LookupError("Customization request not found.")
    if int(req_row["freelancer_id"]) != int(freelancer_id):
        raise PermissionError("You are not authorized to quote another freelancer's request.")

    if price < 0:
        raise ValueError("Quoted price cannot be negative.")
    if delivery_days <= 0:
        raise ValueError("Estimated delivery time must be at least 1 day.")
    if not work_scope.strip():
        raise ValueError("Work scope is required.")

    max_row = conn.execute(
        """
        SELECT COALESCE(MAX(version_number), 0) AS max_ver
        FROM customization_quotations
        WHERE customization_request_id = ?
        """,
        (int(customization_request_id),),
    ).fetchone()
    next_version = int(max_row["max_ver"]) + 1 if max_row else 1

    # Preserve history: mark earlier latest quote as superseded rather than deleting/overwriting.
    conn.execute(
        """
        UPDATE customization_quotations
        SET
            is_latest = 0,
            status = CASE WHEN status = 'pending' THEN 'superseded' ELSE status END
        WHERE customization_request_id = ? AND is_latest = 1
        """,
        (int(customization_request_id),),
    )

    cursor = conn.execute(
        """
        INSERT INTO customization_quotations (
            customization_request_id,
            freelancer_id,
            version_number,
            is_latest,
            price,
            currency,
            delivery_days,
            work_scope,
            included_deliverables,
            exclusions,
            additional_notes,
            status
        )
        VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, 'pending')
        """,
        (
            int(customization_request_id),
            int(freelancer_id),
            next_version,
            float(price),
            (currency or "INR").strip().upper(),
            int(delivery_days),
            work_scope.strip(),
            included_deliverables.strip(),
            exclusions.strip(),
            additional_notes.strip(),
        ),
    )

    conn.execute(
        """
        UPDATE customization_requests
        SET status = 'quoted', updated_at = datetime('now')
        WHERE id = ? AND freelancer_id = ?
        """,
        (int(customization_request_id), int(freelancer_id)),
    )
    conn.commit()

    created = get_quotation_by_id(int(cursor.lastrowid))
    if created is None:
        raise RuntimeError("Failed to retrieve created quotation.")
    return created


def get_quotation_by_id(quotation_id: int) -> dict[str, Any] | None:
    """Fetch a single quotation joined with request, design, and user info."""
    conn = get_db()
    row = conn.execute(
        """
        SELECT
            cq.*,
            cr.client_id,
            cr.design_id,
            cr.design_base_price_snapshot,
            cr.status AS request_status,
            d.title AS design_title,
            d.category AS design_category,
            fu.full_name AS freelancer_name,
            COALESCE(cu.full_name, 'Guest Client') AS client_name
        FROM customization_quotations cq
        INNER JOIN customization_requests cr ON cr.id = cq.customization_request_id
        INNER JOIN designs d ON d.id = cr.design_id
        INNER JOIN users fu ON fu.id = cq.freelancer_id
        LEFT JOIN users cu ON cu.id = cr.client_id
        WHERE cq.id = ?
        """,
        (int(quotation_id),),
    ).fetchone()
    return _row_to_dict(row)


def list_quotations_for_request(customization_request_id: int) -> list[dict[str, Any]]:
    """Return full quotation history for a customization request (latest first)."""
    conn = get_db()
    rows = conn.execute(
        """
        SELECT
            cq.*,
            fu.full_name AS freelancer_name
        FROM customization_quotations cq
        INNER JOIN users fu ON fu.id = cq.freelancer_id
        WHERE cq.customization_request_id = ?
        ORDER BY cq.version_number DESC, cq.id DESC
        """,
        (int(customization_request_id),),
    ).fetchall()
    return [_row_to_dict(row) for row in rows if row is not None]


def list_quotations_for_freelancer(freelancer_id: int) -> list[dict[str, Any]]:
    """Return all quotations submitted by a freelancer (including superseded history)."""
    conn = get_db()
    rows = conn.execute(
        """
        SELECT
            cq.*,
            cr.client_id,
            d.title AS design_title,
            d.category AS design_category,
            COALESCE(cu.full_name, 'Guest Client') AS client_name
        FROM customization_quotations cq
        INNER JOIN customization_requests cr ON cr.id = cq.customization_request_id
        INNER JOIN designs d ON d.id = cr.design_id
        LEFT JOIN users cu ON cu.id = cr.client_id
        WHERE cq.freelancer_id = ?
        ORDER BY cq.created_at DESC, cq.id DESC
        """,
        (int(freelancer_id),),
    ).fetchall()
    return [_row_to_dict(row) for row in rows if row is not None]


def list_quotations_for_client(client_id: int) -> list[dict[str, Any]]:
    """Return all quotations received on a client's customization requests."""
    conn = get_db()
    rows = conn.execute(
        """
        SELECT
            cq.*,
            cr.design_id,
            cr.design_base_price_snapshot,
            cr.status AS request_status,
            d.title AS design_title,
            d.category AS design_category,
            fu.full_name AS freelancer_name
        FROM customization_quotations cq
        INNER JOIN customization_requests cr ON cr.id = cq.customization_request_id
        INNER JOIN designs d ON d.id = cr.design_id
        INNER JOIN users fu ON fu.id = cq.freelancer_id
        WHERE cr.client_id = ?
        ORDER BY cq.is_latest DESC, cq.created_at DESC, cq.id DESC
        """,
        (int(client_id),),
    ).fetchall()
    return [_row_to_dict(row) for row in rows if row is not None]


def respond_to_quotation(
    quotation_id: int,
    client_id: int,
    decision: str,
    response_note: str = "",
) -> dict[str, Any]:
    """Accept or decline the latest pending quotation strictly for the owning client."""
    normalized = (decision or "").strip().lower()
    if normalized not in ("accepted", "declined"):
        raise ValueError("Decision must be either 'accepted' or 'declined'.")

    conn = get_db()
    row = conn.execute(
        """
        SELECT
            cq.id, cq.customization_request_id, cq.is_latest, cq.status,
            cr.client_id
        FROM customization_quotations cq
        INNER JOIN customization_requests cr ON cr.id = cq.customization_request_id
        WHERE cq.id = ?
        """,
        (int(quotation_id),),
    ).fetchone()
    if row is None:
        raise LookupError("Quotation not found.")
    if row["client_id"] is None or int(row["client_id"]) != int(client_id):
        raise PermissionError("You are not authorized to respond to this quotation.")
    if int(row["is_latest"]) != 1:
        raise ValueError("Only the latest quotation version can be accepted or declined.")
    if row["status"] != "pending":
        raise ValueError(f"This quotation has already been {row['status']}.")

    if normalized == "accepted":
        # Preserve prior accepted version data intact in history; mark superseded so commitments don't double-count.
        conn.execute(
            """
            UPDATE customization_quotations
            SET status = 'superseded'
            WHERE customization_request_id = ? AND id != ? AND status = 'accepted'
            """,
            (int(row["customization_request_id"]), int(quotation_id)),
        )

    conn.execute(
        """
        UPDATE customization_quotations
        SET
            status = ?,
            client_response_note = ?,
            responded_at = datetime('now')
        WHERE id = ?
        """,
        (normalized, response_note.strip(), int(quotation_id)),
    )

    next_request_status = "accepted" if normalized == "accepted" else "clarification_needed"
    conn.execute(
        """
        UPDATE customization_requests
        SET status = ?, updated_at = datetime('now')
        WHERE id = ?
        """,
        (next_request_status, int(row["customization_request_id"])),
    )
    conn.commit()

    updated = get_quotation_by_id(int(quotation_id))
    if updated is None:
        raise RuntimeError("Failed to retrieve updated quotation.")
    return updated
