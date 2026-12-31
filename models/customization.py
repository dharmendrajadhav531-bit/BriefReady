"""Customization request persistence helpers (Stages 3 & 4).

Freelancer-controlled base prices are always read from the authoritative
designs row at save time so clients can never overwrite freelancer pricing.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from database.db import get_db

ALLOWED_REQUEST_STATUSES = (
    "received",
    "reviewing",
    "clarification_needed",
    "quoted",
    "accepted",
)

REQUEST_STATUS_LABELS: dict[str, str] = {
    "draft": "Draft",
    "submitted": "Received",
    "received": "Received",
    "in_review": "Reviewing",
    "reviewing": "Reviewing",
    "clarification_needed": "Clarification Needed",
    "quoted": "Quoted",
    "accepted": "Accepted",
    "declined": "Declined",
    "archived": "Archived",
}


def format_status_label(status: str | None) -> str:
    if not status:
        return "Received"
    return REQUEST_STATUS_LABELS.get(status, status.replace("_", " ").title())


def _format_customization_row(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    raw_analysis = data.get("analysis_json")
    if raw_analysis:
        try:
            data["analysis"] = json.loads(raw_analysis)
        except (ValueError, TypeError):
            data["analysis"] = None
    else:
        data["analysis"] = None
    if "design_is_demo" in data:
        data["design_is_demo"] = bool(data["design_is_demo"])
    data["status_label"] = format_status_label(data.get("status"))
    return data


def create_customization_request(
    design: dict[str, Any],
    fields: dict[str, str],
    combined_request: str,
    analysis: dict[str, Any] | None = None,
    structured_brief: str | None = None,
    client_id: int | None = None,
) -> dict[str, Any]:
    """Insert a customization request linked to an authoritative design snapshot."""
    conn = get_db()
    cursor = conn.execute(
        """
        INSERT INTO customization_requests (
            design_id,
            freelancer_id,
            client_id,
            design_base_price_snapshot,
            currency,
            color_changes,
            font_preferences,
            layout_changes,
            pages_changes,
            features_to_add,
            content_changes,
            reference_url,
            additional_instructions,
            combined_request,
            analysis_json,
            structured_brief,
            status
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'received')
        """,
        (
            int(design["id"]),
            int(design["freelancer_id"]),
            int(client_id) if client_id is not None else None,
            float(design["base_price"]),
            str(design["currency"]),
            fields.get("color_changes", ""),
            fields.get("font_preferences", ""),
            fields.get("layout_changes", ""),
            fields.get("pages_changes", ""),
            fields.get("features_to_add", ""),
            fields.get("content_changes", ""),
            fields.get("reference_url", ""),
            fields.get("additional_instructions", ""),
            combined_request,
            json.dumps(analysis) if analysis is not None else None,
            structured_brief if structured_brief is not None else "",
        ),
    )
    conn.commit()
    created = get_customization_request_by_id(int(cursor.lastrowid))
    if created is None:
        raise RuntimeError("Failed to retrieve saved customization request.")
    return created


def get_customization_request_by_id(request_id: int) -> dict[str, Any] | None:
    """Fetch a saved customization request with design, client, & freelancer metadata."""
    conn = get_db()
    row = conn.execute(
        """
        SELECT
            cr.*,
            d.title AS design_title,
            d.category AS design_category,
            d.preview_image AS design_preview_image,
            d.base_price AS current_design_base_price,
            d.currency AS current_design_currency,
            d.delivery_days AS design_delivery_days,
            d.is_demo AS design_is_demo,
            u.full_name AS freelancer_name,
            cu.full_name AS client_name,
            cu.email AS client_email
        FROM customization_requests cr
        INNER JOIN designs d ON d.id = cr.design_id
        INNER JOIN users u ON u.id = cr.freelancer_id
        LEFT JOIN users cu ON cu.id = cr.client_id
        WHERE cr.id = ?
        """,
        (request_id,),
    ).fetchone()
    return _format_customization_row(row) if row is not None else None


def update_customization_status(request_id: int, freelancer_id: int, new_status: str) -> bool:
    """Update request status strictly for the assigned freelancer."""
    normalized = (new_status or "").strip().lower()
    if normalized not in ALLOWED_REQUEST_STATUSES:
        raise ValueError(
            f"Invalid status '{new_status}'. Allowed: {', '.join(ALLOWED_REQUEST_STATUSES)}."
        )
    conn = get_db()
    cursor = conn.execute(
        """
        UPDATE customization_requests
        SET status = ?, updated_at = datetime('now')
        WHERE id = ? AND freelancer_id = ?
        """,
        (normalized, int(request_id), int(freelancer_id)),
    )
    conn.commit()
    return cursor.rowcount > 0


def list_customization_requests_for_client(client_id: int) -> list[dict[str, Any]]:
    """Return customization requests submitted by a specific client with latest quote info."""
    conn = get_db()
    rows = conn.execute(
        """
        SELECT
            cr.id,
            cr.design_id,
            cr.design_base_price_snapshot,
            cr.currency,
            cr.status,
            cr.created_at,
            d.title AS design_title,
            d.category AS design_category,
            d.is_demo AS design_is_demo,
            u.full_name AS freelancer_name,
            (SELECT COUNT(*) FROM customization_quotations cq WHERE cq.customization_request_id = cr.id) AS quote_count,
            (SELECT cq.price FROM customization_quotations cq WHERE cq.customization_request_id = cr.id AND cq.is_latest = 1 LIMIT 1) AS latest_quote_price,
            (SELECT cq.status FROM customization_quotations cq WHERE cq.customization_request_id = cr.id AND cq.is_latest = 1 LIMIT 1) AS latest_quote_status
        FROM customization_requests cr
        INNER JOIN designs d ON d.id = cr.design_id
        INNER JOIN users u ON u.id = cr.freelancer_id
        WHERE cr.client_id = ?
        ORDER BY cr.created_at DESC, cr.id DESC
        """,
        (client_id,),
    ).fetchall()
    return [_format_customization_row(row) for row in rows]


def list_customization_requests_for_freelancer(
    freelancer_id: int,
    status_filter: str = "",
) -> list[dict[str, Any]]:
    """Return customization requests targeting a freelancer's designs."""
    clauses = ["cr.freelancer_id = ?"]
    params: list[Any] = [int(freelancer_id)]

    if status_filter and status_filter in ALLOWED_REQUEST_STATUSES:
        if status_filter == "received":
            clauses.append("cr.status IN ('received', 'submitted')")
        elif status_filter == "reviewing":
            clauses.append("cr.status IN ('reviewing', 'in_review')")
        else:
            clauses.append("cr.status = ?")
            params.append(status_filter)

    where_sql = " AND ".join(clauses)
    conn = get_db()
    rows = conn.execute(
        f"""
        SELECT
            cr.id,
            cr.design_id,
            cr.client_id,
            cr.design_base_price_snapshot,
            cr.currency,
            cr.status,
            cr.created_at,
            cr.updated_at,
            d.title AS design_title,
            d.category AS design_category,
            d.is_demo AS design_is_demo,
            COALESCE(cu.full_name, 'Guest Client') AS client_name,
            (SELECT COUNT(*) FROM customization_quotations cq WHERE cq.customization_request_id = cr.id) AS quote_count,
            (SELECT cq.price FROM customization_quotations cq WHERE cq.customization_request_id = cr.id AND cq.is_latest = 1 LIMIT 1) AS latest_quote_price,
            (SELECT cq.status FROM customization_quotations cq WHERE cq.customization_request_id = cr.id AND cq.is_latest = 1 LIMIT 1) AS latest_quote_status
        FROM customization_requests cr
        INNER JOIN designs d ON d.id = cr.design_id
        LEFT JOIN users cu ON cu.id = cr.client_id
        WHERE {where_sql}
        ORDER BY cr.updated_at DESC, cr.id DESC
        """,
        params,
    ).fetchall()
    return [_format_customization_row(row) for row in rows]
