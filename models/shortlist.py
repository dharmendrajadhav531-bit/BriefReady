"""Persisted design comparison shortlist (maximum 3 designs per user/session)."""

from __future__ import annotations

from typing import Any

from database.db import get_db
from models.design import _format_design_row

MAX_SHORTLIST_ITEMS = 3


def _owner_filter(user_id: int | None, guest_key: str | None) -> tuple[str, list[Any]]:
    if user_id is not None:
        return "ds.user_id = ?", [int(user_id)]
    return "ds.user_id IS NULL AND ds.guest_session_key = ?", [str(guest_key or "")]


def list_shortlist_ids(user_id: int | None, guest_key: str | None) -> list[int]:
    if user_id is None and not guest_key:
        return []
    clause, params = _owner_filter(user_id, guest_key)
    conn = get_db()
    rows = conn.execute(
        f"""
        SELECT ds.design_id
        FROM design_shortlists ds
        INNER JOIN designs d ON d.id = ds.design_id AND d.is_published = 1
        WHERE {clause}
        ORDER BY ds.created_at ASC, ds.id ASC
        """,
        params,
    ).fetchall()
    return [int(r["design_id"]) for r in rows]


def list_shortlist_designs(user_id: int | None, guest_key: str | None) -> list[dict[str, Any]]:
    if user_id is None and not guest_key:
        return []
    clause, params = _owner_filter(user_id, guest_key)
    conn = get_db()
    rows = conn.execute(
        f"""
        SELECT
            d.*,
            u.full_name AS freelancer_name,
            COALESCE(fp.headline, '') AS freelancer_headline,
            COALESCE(fp.skills, '') AS freelancer_skills,
            COALESCE(fp.availability, 'open') AS freelancer_availability,
            ds.created_at AS shortlisted_at
        FROM design_shortlists ds
        INNER JOIN designs d ON d.id = ds.design_id AND d.is_published = 1
        INNER JOIN users u ON u.id = d.freelancer_id
        LEFT JOIN freelancer_profiles fp ON fp.user_id = u.id
        WHERE {clause}
        ORDER BY ds.created_at ASC, ds.id ASC
        LIMIT ?
        """,
        [*params, MAX_SHORTLIST_ITEMS],
    ).fetchall()
    return [_format_design_row(r) for r in rows]


def add_to_shortlist(
    design_id: int,
    user_id: int | None,
    guest_key: str | None,
) -> tuple[bool, str]:
    conn = get_db()
    design = conn.execute(
        "SELECT id FROM designs WHERE id = ? AND is_published = 1",
        (int(design_id),),
    ).fetchone()
    if design is None:
        return False, "Design not found or not published."

    existing_ids = list_shortlist_ids(user_id, guest_key)
    if int(design_id) in existing_ids:
        return True, "Design is already in your shortlist."
    if len(existing_ids) >= MAX_SHORTLIST_ITEMS:
        return False, f"You can compare up to {MAX_SHORTLIST_ITEMS} designs at a time. Remove one first."

    conn.execute(
        """
        INSERT INTO design_shortlists (user_id, guest_session_key, design_id)
        VALUES (?, ?, ?)
        """,
        (int(user_id) if user_id is not None else None, None if user_id is not None else str(guest_key), int(design_id)),
    )
    conn.commit()
    return True, "Added to comparison shortlist."


def remove_from_shortlist(
    design_id: int,
    user_id: int | None,
    guest_key: str | None,
) -> bool:
    clause, params = _owner_filter(user_id, guest_key)
    conn = get_db()
    cursor = conn.execute(
        f"DELETE FROM design_shortlists WHERE id IN (SELECT ds.id FROM design_shortlists ds WHERE {clause} AND ds.design_id = ?)",
        [*params, int(design_id)],
    )
    conn.commit()
    return cursor.rowcount > 0
