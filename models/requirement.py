"""Shared requirement approval tracking, immutable history, and scope snapshots."""

from __future__ import annotations

import json
from typing import Any

from database.db import get_db
from services.ai.scope_diff import compute_scope_diff

REQUIREMENT_STATUSES = ("pending", "accepted", "needs_clarification", "changed")

REQUIREMENT_STATUS_LABELS = {
    "pending": "Pending",
    "accepted": "Accepted",
    "needs_clarification": "Needs Clarification",
    "changed": "Changed",
}


def list_requirements(request_id: int, include_inactive: bool = False) -> list[dict[str, Any]]:
    conn = get_db()
    clause = "WHERE pr.customization_request_id = ?"
    if not include_inactive:
        clause += " AND pr.is_active = 1"
    rows = conn.execute(
        f"""
        SELECT
            pr.*,
            COALESCE(u.full_name, 'System') AS updated_by_name
        FROM project_requirements pr
        LEFT JOIN users u ON u.id = pr.updated_by_id
        {clause}
        ORDER BY pr.id ASC
        """,
        (int(request_id),),
    ).fetchall()
    items: list[dict[str, Any]] = []
    for row in rows:
        data = dict(row)
        data["is_active"] = bool(data.get("is_active"))
        data["status_label"] = REQUIREMENT_STATUS_LABELS.get(data["status"], data["status"].title())
        items.append(data)
    return items


def list_requirement_history(request_id: int, limit: int = 80) -> list[dict[str, Any]]:
    conn = get_db()
    rows = conn.execute(
        """
        SELECT
            rh.*,
            COALESCE(u.full_name, 'System') AS changed_by_name
        FROM requirement_history rh
        LEFT JOIN users u ON u.id = rh.changed_by_id
        WHERE rh.customization_request_id = ?
        ORDER BY rh.id DESC
        LIMIT ?
        """,
        (int(request_id), max(1, min(int(limit), 200))),
    ).fetchall()
    return [dict(r) for r in rows]


def _log_history(
    conn: Any,
    requirement_id: int,
    customization_request_id: int,
    version: int,
    prev_desc: str,
    new_desc: str,
    prev_status: str,
    new_status: str,
    action: str,
    note: str,
    changed_by_id: int | None,
) -> None:
    conn.execute(
        """
        INSERT INTO requirement_history (
            requirement_id, customization_request_id, version,
            previous_description, new_description,
            previous_status, new_status, action, note, changed_by_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            int(requirement_id),
            int(customization_request_id),
            int(version),
            prev_desc,
            new_desc,
            prev_status,
            new_status,
            action,
            note[:500],
            int(changed_by_id) if changed_by_id is not None else None,
        ),
    )


def seed_requirements_from_analysis(
    request_id: int,
    analysis: dict[str, Any] | None,
    created_by_id: int | None = None,
) -> list[dict[str, Any]]:
    """Populate initial tracked requirements from AI analysis if none exist yet."""
    existing = list_requirements(request_id, include_inactive=True)
    if existing:
        return existing

    sections = (analysis or {}).get("sections") or {}
    conn = get_db()

    to_insert: list[tuple[str, str, str, str]] = []
    for item in sections.get("confirmed_requirements") or []:
        detail = str(item.get("detail") or "").strip()
        if detail:
            to_insert.append((detail, str(item.get("category") or "Confirmed"), "ai_confirmed", "pending"))

    for item in sections.get("unclear_requirements") or []:
        topic = str(item.get("topic") or "Unclear").strip()
        issue = str(item.get("issue") or "").strip()
        desc = f"{topic}: {issue}".strip(": ")
        if desc:
            to_insert.append((desc, "Clarification", "ai_unclear", "needs_clarification"))

    for item in sections.get("missing_decisions") or []:
        label = str(item.get("item") or "").strip()
        reason = str(item.get("reason") or "").strip()
        desc = f"{label} — {reason}".strip(" —")
        if desc:
            to_insert.append((desc, "Decision Needed", "ai_missing", "needs_clarification"))

    for desc, cat, source, status in to_insert[:20]:
        cursor = conn.execute(
            """
            INSERT INTO project_requirements (
                customization_request_id, description, category, source,
                version, status, updated_by_id
            )
            VALUES (?, ?, ?, ?, 1, ?, ?)
            """,
            (int(request_id), desc[:1000], cat[:80], source, status, created_by_id),
        )
        req_id = int(cursor.lastrowid)
        _log_history(
            conn,
            requirement_id=req_id,
            customization_request_id=request_id,
            version=1,
            prev_desc="",
            new_desc=desc[:1000],
            prev_status="",
            new_status=status,
            action="seeded_from_analysis",
            note=f"Extracted from {source}",
            changed_by_id=created_by_id,
        )

    conn.commit()
    return list_requirements(request_id)


def create_requirement(
    request_id: int,
    description: str,
    category: str,
    user_id: int,
    source: str = "manual_addition",
    project_id: int | None = None,
) -> dict[str, Any]:
    desc = (description or "").strip()
    if len(desc) < 4:
        raise ValueError("Requirement description must be at least 4 characters.")
    if len(desc) > 1000:
        raise ValueError("Requirement description must be 1,000 characters or fewer.")
    cat = (category or "General").strip()[:80] or "General"

    conn = get_db()
    cursor = conn.execute(
        """
        INSERT INTO project_requirements (
            customization_request_id, project_id, description, category,
            source, version, status, updated_by_id
        )
        VALUES (?, ?, ?, ?, ?, 1, 'pending', ?)
        """,
        (int(request_id), int(project_id) if project_id else None, desc, cat, source[:60], int(user_id)),
    )
    req_id = int(cursor.lastrowid)
    _log_history(
        conn,
        requirement_id=req_id,
        customization_request_id=request_id,
        version=1,
        prev_desc="",
        new_desc=desc,
        prev_status="",
        new_status="pending",
        action="created",
        note="New requirement proposed",
        changed_by_id=user_id,
    )
    conn.commit()
    return next(item for item in list_requirements(request_id) if item["id"] == req_id)


def update_requirement_item(
    requirement_id: int,
    user_id: int,
    *,
    new_description: str | None = None,
    new_category: str | None = None,
    new_status: str | None = None,
    note: str = "",
) -> dict[str, Any]:
    """Update a requirement while preserving history.

    An approved ('accepted') requirement edited for wording is NEVER silently
    kept as 'accepted' — it automatically transitions to 'changed' with a
    version bump so both parties explicitly re-approve it.
    """
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM project_requirements WHERE id = ?",
        (int(requirement_id),),
    ).fetchone()
    if row is None:
        raise LookupError("Requirement not found.")

    prev_desc = str(row["description"])
    prev_status = str(row["status"])
    prev_version = int(row["version"])
    prev_cat = str(row["category"])
    request_id = int(row["customization_request_id"])

    target_desc = prev_desc if new_description is None else new_description.strip()
    if len(target_desc) < 4:
        raise ValueError("Requirement description must be at least 4 characters.")
    if len(target_desc) > 1000:
        raise ValueError("Requirement description must be 1,000 characters or fewer.")

    target_cat = prev_cat if new_category is None else (new_category.strip()[:80] or prev_cat)
    desc_modified = target_desc != prev_desc or target_cat != prev_cat

    if new_status is not None:
        norm_status = new_status.strip().lower()
        if norm_status not in REQUIREMENT_STATUSES:
            raise ValueError(f"Invalid requirement status '{new_status}'.")
    else:
        norm_status = prev_status

    # Never silently overwrite an approved requirement when description changes
    if desc_modified and prev_status == "accepted":
        norm_status = "changed"
    elif desc_modified and new_status is None and prev_status != "pending":
        norm_status = "changed"

    next_version = prev_version + 1 if (desc_modified or norm_status != prev_status) else prev_version
    action = "edited" if desc_modified else f"status_{norm_status}"

    conn.execute(
        """
        UPDATE project_requirements
        SET
            description = ?,
            category = ?,
            status = ?,
            version = ?,
            updated_by_id = ?,
            updated_at = datetime('now')
        WHERE id = ?
        """,
        (target_desc, target_cat, norm_status, next_version, int(user_id), int(requirement_id)),
    )
    _log_history(
        conn,
        requirement_id=int(requirement_id),
        customization_request_id=request_id,
        version=next_version,
        prev_desc=prev_desc,
        new_desc=target_desc,
        prev_status=prev_status,
        new_status=norm_status,
        action=action,
        note=note.strip()[:500],
        changed_by_id=user_id,
    )
    conn.commit()
    return next(item for item in list_requirements(request_id, include_inactive=True) if item["id"] == int(requirement_id))


def remove_requirement_item(requirement_id: int, user_id: int, note: str = "") -> dict[str, Any]:
    """Soft-remove a requirement so scope-change diff can report removed baseline items."""
    conn = get_db()
    row = conn.execute("SELECT * FROM project_requirements WHERE id = ?", (int(requirement_id),)).fetchone()
    if row is None:
        raise LookupError("Requirement not found.")
    req_id = int(row["id"])
    request_id = int(row["customization_request_id"])
    next_version = int(row["version"]) + 1
    conn.execute(
        """
        UPDATE project_requirements
        SET is_active = 0, version = ?, updated_by_id = ?, updated_at = datetime('now')
        WHERE id = ?
        """,
        (next_version, int(user_id), req_id),
    )
    _log_history(
        conn,
        requirement_id=req_id,
        customization_request_id=request_id,
        version=next_version,
        prev_desc=str(row["description"]),
        new_desc=str(row["description"]),
        prev_status=str(row["status"]),
        new_status="removed",
        action="removed",
        note=note.strip()[:500] or "Removed from active scope",
        changed_by_id=user_id,
    )
    conn.commit()
    return dict(row)


def capture_scope_snapshot(
    request_id: int,
    *,
    quotation_id: int | None = None,
    project_id: int | None = None,
    label: str = "Accepted quotation baseline",
    created_by_id: int | None = None,
) -> dict[str, Any]:
    """Freeze the current active requirements as an immutable scope baseline."""
    active_reqs = list_requirements(request_id)
    serializable = [
        {
            "id": r["id"],
            "description": r["description"],
            "category": r["category"],
            "version": r["version"],
            "status": r["status"],
        }
        for r in active_reqs
    ]
    conn = get_db()
    cursor = conn.execute(
        """
        INSERT INTO scope_snapshots (
            customization_request_id, project_id, quotation_id,
            snapshot_label, requirements_json, created_by_id
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            int(request_id),
            int(project_id) if project_id else None,
            int(quotation_id) if quotation_id else None,
            label[:160],
            json.dumps(serializable),
            int(created_by_id) if created_by_id else None,
        ),
    )
    conn.commit()
    return {
        "id": int(cursor.lastrowid),
        "label": label,
        "requirements": serializable,
    }


def get_latest_scope_snapshot(request_id: int) -> dict[str, Any] | None:
    conn = get_db()
    row = conn.execute(
        """
        SELECT *
        FROM scope_snapshots
        WHERE customization_request_id = ?
        ORDER BY id DESC
        LIMIT 1
        """,
        (int(request_id),),
    ).fetchone()
    if row is None:
        return None
    data = dict(row)
    try:
        data["requirements"] = json.loads(data.get("requirements_json") or "[]")
    except (ValueError, TypeError):
        data["requirements"] = []
    return data


def get_scope_diff_for_request(request_id: int) -> dict[str, Any]:
    snapshot = get_latest_scope_snapshot(request_id)
    current = list_requirements(request_id)
    baseline = snapshot["requirements"] if snapshot else None
    diff = compute_scope_diff(baseline, current)
    if snapshot:
        diff["baseline_snapshot_id"] = snapshot["id"]
        diff["baseline_label"] = snapshot["snapshot_label"]
        diff["baseline_created_at"] = snapshot["created_at"]
    return diff
