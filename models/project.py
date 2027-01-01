"""Project, customization, quotation, and dashboard chart aggregation queries."""

from __future__ import annotations

import json
from typing import Any

from database.db import get_db

PROJECT_STATUS_ORDER = (
    "request_submitted",
    "requirements_clarified",
    "quoted",
    "accepted",
    "in_progress",
    "client_review",
    "revisions",
    "delivered",
    "completed",
)

PROJECT_STATUS_LABELS: dict[str, str] = {
    "draft": "Draft",
    "submitted": "Request Submitted",
    "request_submitted": "Request Submitted",
    "requirements_clarified": "Requirements Clarified",
    "in_review": "In Review",
    "quoted": "Quoted",
    "accepted": "Accepted",
    "active": "In Progress",
    "in_progress": "In Progress",
    "client_review": "Client Review",
    "revisions": "Revisions",
    "delivered": "Delivered",
    "completed": "Completed",
    "cancelled": "Cancelled",
}

MILESTONE_STATUSES = ("pending", "in_progress", "review", "completed")


def record_readiness_snapshot(
    readiness: dict[str, Any] | None,
    *,
    user_id: int | None = None,
    customization_request_id: int | None = None,
    source: str = "clarify",
) -> None:
    if not readiness or "score" not in readiness:
        return
    conn = get_db()
    conn.execute(
        """
        INSERT INTO readiness_history (
            user_id, customization_request_id, overall_status, score, criteria_json, source
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            int(user_id) if user_id is not None else None,
            int(customization_request_id) if customization_request_id is not None else None,
            str(readiness.get("overall_status") or "Missing"),
            float(readiness.get("score") or 0.0),
            json.dumps(readiness.get("criteria") or []),
            str(source)[:40],
        ),
    )
    conn.commit()


def activate_project_from_accepted_quotation(
    *,
    quotation: dict[str, Any],
    request_record: dict[str, Any],
) -> dict[str, Any]:
    """Create or activate a shared project workspace ONLY after quotation acceptance."""
    if quotation.get("status") != "accepted":
        raise ValueError("Project workspace can only be activated after a quotation is accepted.")
    client_id = request_record.get("client_id")
    if client_id is None:
        raise ValueError("Only signed-in client requests with an accepted quotation can activate a project workspace.")

    conn = get_db()
    existing = conn.execute(
        "SELECT id FROM projects WHERE customization_request_id = ? LIMIT 1",
        (int(request_record["id"]),),
    ).fetchone()

    brief = str(request_record.get("structured_brief") or "")
    title = f"{request_record.get('design_title') or 'Website Project'} — Request #{request_record['id']}"
    if existing is not None:
        proj_id = int(existing["id"])
        conn.execute(
            """
            UPDATE projects
            SET
                accepted_quotation_id = ?,
                approved_brief = ?,
                target_delivery_days = ?,
                approved_at = COALESCE(approved_at, datetime('now')),
                status = CASE WHEN status IN ('draft', 'submitted', 'quoted', 'request_submitted') THEN 'accepted' ELSE status END,
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (int(quotation["id"]), brief, int(quotation["delivery_days"]), proj_id),
        )
        conn.commit()
    else:
        cursor = conn.execute(
            """
            INSERT INTO projects (
                client_id, freelancer_id, design_id,
                customization_request_id, accepted_quotation_id,
                title, raw_idea, structured_brief, approved_brief,
                budget_min, budget_max, progress_percent, target_delivery_days,
                approved_at, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 10, ?, datetime('now'), 'accepted')
            """,
            (
                int(client_id),
                int(request_record["freelancer_id"]),
                int(request_record["design_id"]),
                int(request_record["id"]),
                int(quotation["id"]),
                title[:180],
                str(request_record.get("combined_request") or ""),
                brief,
                brief,
                float(quotation["price"]),
                float(quotation["price"]),
                int(quotation["delivery_days"]),
            ),
        )
        proj_id = int(cursor.lastrowid)
        # Seed default initial milestones transparently
        default_milestones = [
            ("Scope & Requirement Sign-Off", "Confirm approved brief and assets with client.", "completed", 1),
            ("Design & Customization Build", "Apply approved layout, colour, and feature customizations.", "pending", 2),
            ("Client Review & Revisions", "Share preview for feedback and agreed adjustments.", "pending", 3),
            ("Final Delivery & Handover", "Deliver final build and close project.", "pending", 4),
        ]
        for m_title, m_desc, m_status, order in default_milestones:
            conn.execute(
                """
                INSERT INTO project_milestones (project_id, title, description, status, sort_order)
                VALUES (?, ?, ?, ?, ?)
                """,
                (proj_id, m_title, m_desc, m_status, order),
            )
        conn.commit()

    return get_project_by_id(proj_id)  # type: ignore[return-value]


def get_project_by_id(project_id: int) -> dict[str, Any] | None:
    conn = get_db()
    row = conn.execute(
        """
        SELECT
            p.*,
            cu.full_name AS client_name,
            cu.email AS client_email,
            fu.full_name AS freelancer_name,
            fu.email AS freelancer_email,
            d.title AS design_title,
            d.category AS design_category,
            d.preview_image AS design_preview_image,
            cq.price AS accepted_price,
            cq.currency AS accepted_currency,
            cq.version_number AS accepted_version,
            cq.delivery_days AS accepted_delivery_days,
            cq.work_scope AS accepted_scope
        FROM projects p
        INNER JOIN users cu ON cu.id = p.client_id
        LEFT JOIN users fu ON fu.id = p.freelancer_id
        LEFT JOIN designs d ON d.id = p.design_id
        LEFT JOIN customization_quotations cq ON cq.id = p.accepted_quotation_id
        WHERE p.id = ?
        """,
        (int(project_id),),
    ).fetchone()
    if row is None:
        return None
    data = dict(row)
    data["status_label"] = PROJECT_STATUS_LABELS.get(data["status"], data["status"].replace("_", " ").title())
    return data


def get_project_for_request(request_id: int) -> dict[str, Any] | None:
    conn = get_db()
    row = conn.execute(
        "SELECT id FROM projects WHERE customization_request_id = ? LIMIT 1",
        (int(request_id),),
    ).fetchone()
    if row is None:
        return None
    return get_project_by_id(int(row["id"]))


def list_projects_for_user(user_id: int, role: str) -> list[dict[str, Any]]:
    conn = get_db()
    col = "p.freelancer_id" if role == "freelancer" else "p.client_id"
    rows = conn.execute(
        f"""
        SELECT
            p.*,
            cu.full_name AS client_name,
            fu.full_name AS freelancer_name,
            d.title AS design_title,
            d.category AS design_category,
            cq.price AS accepted_price,
            cq.currency AS accepted_currency,
            cq.version_number AS accepted_version
        FROM projects p
        INNER JOIN users cu ON cu.id = p.client_id
        LEFT JOIN users fu ON fu.id = p.freelancer_id
        LEFT JOIN designs d ON d.id = p.design_id
        LEFT JOIN customization_quotations cq ON cq.id = p.accepted_quotation_id
        WHERE {col} = ?
        ORDER BY p.updated_at DESC, p.id DESC
        """,
        (int(user_id),),
    ).fetchall()
    result = []
    for r in rows:
        item = dict(r)
        item["status_label"] = PROJECT_STATUS_LABELS.get(item["status"], item["status"].replace("_", " ").title())
        result.append(item)
    return result


def user_can_access_project(project: dict[str, Any] | None, user_id: int) -> bool:
    if project is None:
        return False
    allowed = {int(project["client_id"])}
    if project.get("freelancer_id") is not None:
        allowed.add(int(project["freelancer_id"]))
    return int(user_id) in allowed


def update_project_status(project_id: int, new_status: str, progress_percent: int | None = None) -> dict[str, Any]:
    norm = (new_status or "").strip().lower()
    if norm not in PROJECT_STATUS_LABELS:
        raise ValueError(f"Invalid project status '{new_status}'.")
    conn = get_db()
    if progress_percent is not None:
        prog = max(0, min(100, int(progress_percent)))
        conn.execute(
            "UPDATE projects SET status = ?, progress_percent = ?, updated_at = datetime('now') WHERE id = ?",
            (norm, prog, int(project_id)),
        )
    else:
        conn.execute(
            "UPDATE projects SET status = ?, updated_at = datetime('now') WHERE id = ?",
            (norm, int(project_id)),
        )
    conn.commit()
    return get_project_by_id(project_id)  # type: ignore[return-value]


def list_project_milestones(project_id: int) -> list[dict[str, Any]]:
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM project_milestones WHERE project_id = ? ORDER BY sort_order ASC, id ASC",
        (int(project_id),),
    ).fetchall()
    return [dict(r) for r in rows]


def add_project_milestone(project_id: int, title: str, description: str = "", due_date: str | None = None) -> dict[str, Any]:
    clean_title = (title or "").strip()
    if len(clean_title) < 3:
        raise ValueError("Milestone title must be at least 3 characters.")
    conn = get_db()
    order_row = conn.execute(
        "SELECT COALESCE(MAX(sort_order), 0) + 1 AS next_order FROM project_milestones WHERE project_id = ?",
        (int(project_id),),
    ).fetchone()
    cursor = conn.execute(
        """
        INSERT INTO project_milestones (project_id, title, description, due_date, sort_order)
        VALUES (?, ?, ?, ?, ?)
        """,
        (int(project_id), clean_title[:160], description.strip()[:600], (due_date or "").strip() or None, int(order_row["next_order"])),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM project_milestones WHERE id = ?", (int(cursor.lastrowid),)).fetchone()
    return dict(row)


def update_milestone_status(milestone_id: int, project_id: int, status: str) -> bool:
    norm = (status or "").strip().lower()
    if norm not in MILESTONE_STATUSES:
        raise ValueError(f"Invalid milestone status '{status}'.")
    conn = get_db()
    cursor = conn.execute(
        """
        UPDATE project_milestones
        SET status = ?, updated_at = datetime('now')
        WHERE id = ? AND project_id = ?
        """,
        (norm, int(milestone_id), int(project_id)),
    )
    if cursor.rowcount > 0:
        # Automatically recalculate milestone completion percentage transparently
        rows = conn.execute(
            "SELECT status FROM project_milestones WHERE project_id = ?",
            (int(project_id),),
        ).fetchall()
        if rows:
            done = sum(1 for r in rows if r["status"] == "completed")
            pct = int(round((done / len(rows)) * 100))
            conn.execute(
                "UPDATE projects SET progress_percent = ?, updated_at = datetime('now') WHERE id = ?",
                (pct, int(project_id)),
            )
    conn.commit()
    return cursor.rowcount > 0


def list_project_updates(project_id: int) -> list[dict[str, Any]]:
    conn = get_db()
    rows = conn.execute(
        """
        SELECT pu.*, u.full_name AS author_name, u.role AS author_role
        FROM project_updates pu
        INNER JOIN users u ON u.id = pu.author_id
        WHERE pu.project_id = ?
        ORDER BY pu.created_at DESC, pu.id DESC
        """,
        (int(project_id),),
    ).fetchall()
    return [dict(r) for r in rows]


def add_project_update(project_id: int, author_id: int, body: str, progress_percent: int, status_snapshot: str) -> dict[str, Any]:
    text = (body or "").strip()
    if len(text) < 4:
        raise ValueError("Progress update must be at least 4 characters.")
    pct = max(0, min(100, int(progress_percent)))
    conn = get_db()
    cursor = conn.execute(
        """
        INSERT INTO project_updates (project_id, author_id, body, progress_percent, status_snapshot)
        VALUES (?, ?, ?, ?, ?)
        """,
        (int(project_id), int(author_id), text[:2000], pct, status_snapshot),
    )
    conn.execute(
        "UPDATE projects SET progress_percent = ?, updated_at = datetime('now') WHERE id = ?",
        (pct, int(project_id)),
    )
    conn.commit()
    row = conn.execute(
        """
        SELECT pu.*, u.full_name AS author_name, u.role AS author_role
        FROM project_updates pu
        INNER JOIN users u ON u.id = pu.author_id
        WHERE pu.id = ?
        """,
        (int(cursor.lastrowid),),
    ).fetchone()
    return dict(row)


def list_project_files(project_id: int) -> list[dict[str, Any]]:
    conn = get_db()
    rows = conn.execute(
        """
        SELECT pf.*, u.full_name AS uploader_name
        FROM project_files pf
        INNER JOIN users u ON u.id = pf.uploader_id
        WHERE pf.project_id = ?
        ORDER BY pf.created_at DESC, pf.id DESC
        """,
        (int(project_id),),
    ).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        d["is_image"] = bool(d["is_image"])
        items.append(d)
    return items


def add_project_file(
    project_id: int,
    uploader_id: int,
    file_kind: str,
    meta: dict[str, Any],
    caption: str = "",
) -> dict[str, Any]:
    kind = file_kind if file_kind in ("reference_image", "shared_file") else "shared_file"
    conn = get_db()
    cursor = conn.execute(
        """
        INSERT INTO project_files (
            project_id, uploader_id, file_kind, original_filename,
            stored_filename, mime_type, size_bytes, is_image, caption
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            int(project_id),
            int(uploader_id),
            kind,
            meta["original_filename"],
            meta["stored_filename"],
            meta["mime_type"],
            int(meta["size_bytes"]),
            1 if meta["is_image"] else 0,
            caption.strip()[:300],
        ),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM project_files WHERE id = ?", (int(cursor.lastrowid),)).fetchone()
    d = dict(row)
    d["is_image"] = bool(d["is_image"])
    return d


def get_project_file_for_user(file_id: int, user_id: int) -> dict[str, Any] | None:
    conn = get_db()
    row = conn.execute(
        """
        SELECT pf.*, p.client_id, p.freelancer_id
        FROM project_files pf
        INNER JOIN projects p ON p.id = pf.project_id
        WHERE pf.id = ?
        """,
        (int(file_id),),
    ).fetchone()
    if row is None:
        return None
    allowed = {int(row["client_id"])}
    if row["freelancer_id"] is not None:
        allowed.add(int(row["freelancer_id"]))
    if int(user_id) not in allowed:
        return None
    return dict(row)


def _normalize_request_status(status: str) -> str:
    if status == "submitted":
        return "received"
    if status == "in_review":
        return "reviewing"
    return status


def _build_request_status_series(rows: list[Any]) -> list[dict[str, Any]]:
    ordered = [
        ("received", "Received"),
        ("reviewing", "Reviewing"),
        ("clarification_needed", "Clarification"),
        ("quoted", "Quoted"),
        ("accepted", "Accepted"),
    ]
    counts: dict[str, int] = {key: 0 for key, _ in ordered}
    for row in rows:
        key = _normalize_request_status(str(row["status"] or ""))
        if key in counts:
            counts[key] += int(row["total"])
    return [{"key": key, "label": label, "count": counts[key]} for key, label in ordered]


def _build_quotation_status_series(rows: list[Any]) -> list[dict[str, Any]]:
    ordered = [
        ("pending", "Pending"),
        ("accepted", "Accepted"),
        ("declined", "Declined"),
        ("superseded", "Revised / Superseded"),
    ]
    counts: dict[str, int] = {key: 0 for key, _ in ordered}
    for row in rows:
        key = str(row["status"] or "")
        if key in counts:
            counts[key] += int(row["total"])
    return [{"key": key, "label": label, "count": counts[key]} for key, label in ordered]


def get_client_metrics(client_id: int) -> dict[str, int]:
    """Compute live counts for the client dashboard."""
    conn = get_db()
    projects_row = conn.execute(
        "SELECT COUNT(*) AS total FROM projects WHERE client_id = ?",
        (client_id,),
    ).fetchone()
    legacy_quotes_row = conn.execute(
        """
        SELECT COUNT(*) AS total
        FROM quotations q
        INNER JOIN projects p ON p.id = q.project_id
        WHERE p.client_id = ? AND q.status = 'pending'
        """,
        (client_id,),
    ).fetchone()
    custom_quotes_row = conn.execute(
        """
        SELECT COUNT(*) AS total
        FROM customization_quotations cq
        INNER JOIN customization_requests cr ON cr.id = cq.customization_request_id
        WHERE cr.client_id = ? AND cq.is_latest = 1 AND cq.status = 'pending'
        """,
        (client_id,),
    ).fetchone()
    accepted_quotes_row = conn.execute(
        """
        SELECT COUNT(*) AS total
        FROM customization_quotations cq
        INNER JOIN customization_requests cr ON cr.id = cq.customization_request_id
        WHERE cr.client_id = ? AND cq.status = 'accepted'
        """,
        (client_id,),
    ).fetchone()
    messages_row = conn.execute(
        """
        SELECT COUNT(*) AS total
        FROM messages m
        INNER JOIN projects p ON p.id = m.project_id
        WHERE p.client_id = ?
        """,
        (client_id,),
    ).fetchone()
    customizations_row = conn.execute(
        "SELECT COUNT(*) AS total FROM customization_requests WHERE client_id = ?",
        (client_id,),
    ).fetchone()
    return {
        "projects": int(projects_row["total"]) if projects_row else 0,
        "pending_quotes": (
            (int(legacy_quotes_row["total"]) if legacy_quotes_row else 0)
            + (int(custom_quotes_row["total"]) if custom_quotes_row else 0)
        ),
        "accepted_quotes": int(accepted_quotes_row["total"]) if accepted_quotes_row else 0,
        "messages": int(messages_row["total"]) if messages_row else 0,
        "customizations": int(customizations_row["total"]) if customizations_row else 0,
    }


def get_client_chart_data(client_id: int) -> dict[str, Any]:
    """Return real SQLite-backed chart series scoped strictly to client_id."""
    conn = get_db()
    req_rows = conn.execute(
        """
        SELECT status, COUNT(*) AS total
        FROM customization_requests
        WHERE client_id = ?
        GROUP BY status
        """,
        (client_id,),
    ).fetchall()
    quote_rows = conn.execute(
        """
        SELECT cq.status, COUNT(*) AS total
        FROM customization_quotations cq
        INNER JOIN customization_requests cr ON cr.id = cq.customization_request_id
        WHERE cr.client_id = ?
        GROUP BY cq.status
        """,
        (client_id,),
    ).fetchall()

    requests_by_status = _build_request_status_series(req_rows)
    quotations_by_status = _build_quotation_status_series(quote_rows)
    return {
        "role": "client",
        "requests_total": sum(item["count"] for item in requests_by_status),
        "requests_by_status": requests_by_status,
        "quotations_total": sum(item["count"] for item in quotations_by_status),
        "quotations_by_status": quotations_by_status,
    }


def get_freelancer_metrics(freelancer_id: int) -> dict[str, int]:
    """Compute live counts for the freelancer dashboard."""
    conn = get_db()
    designs_row = conn.execute(
        "SELECT COUNT(*) AS total FROM designs WHERE freelancer_id = ?",
        (freelancer_id,),
    ).fetchone()
    published_row = conn.execute(
        "SELECT COUNT(*) AS total FROM designs WHERE freelancer_id = ? AND is_published = 1",
        (freelancer_id,),
    ).fetchone()
    requests_row = conn.execute(
        "SELECT COUNT(*) AS total FROM customization_requests WHERE freelancer_id = ?",
        (freelancer_id,),
    ).fetchone()
    pending_requests_row = conn.execute(
        """
        SELECT COUNT(*) AS total
        FROM customization_requests
        WHERE freelancer_id = ?
          AND status IN ('received', 'submitted', 'reviewing', 'in_review', 'clarification_needed')
        """,
        (freelancer_id,),
    ).fetchone()
    quotes_row = conn.execute(
        "SELECT COUNT(*) AS total FROM customization_quotations WHERE freelancer_id = ?",
        (freelancer_id,),
    ).fetchone()
    pending_quotes_row = conn.execute(
        """
        SELECT COUNT(*) AS total
        FROM customization_quotations
        WHERE freelancer_id = ? AND is_latest = 1 AND status = 'pending'
        """,
        (freelancer_id,),
    ).fetchone()
    accepted_quotes_row = conn.execute(
        """
        SELECT COUNT(*) AS total
        FROM customization_quotations
        WHERE freelancer_id = ? AND status = 'accepted'
        """,
        (freelancer_id,),
    ).fetchone()
    messages_row = conn.execute(
        """
        SELECT COUNT(*) AS total
        FROM messages m
        INNER JOIN projects p ON p.id = m.project_id
        WHERE p.freelancer_id = ?
        """,
        (freelancer_id,),
    ).fetchone()
    return {
        "designs": int(designs_row["total"]) if designs_row else 0,
        "published_designs": int(published_row["total"]) if published_row else 0,
        "requests": int(requests_row["total"]) if requests_row else 0,
        "pending_requests": int(pending_requests_row["total"]) if pending_requests_row else 0,
        "quotations": int(quotes_row["total"]) if quotes_row else 0,
        "pending_quotes": int(pending_quotes_row["total"]) if pending_quotes_row else 0,
        "accepted_quotes": int(accepted_quotes_row["total"]) if accepted_quotes_row else 0,
        "messages": int(messages_row["total"]) if messages_row else 0,
    }


def get_freelancer_chart_data(freelancer_id: int) -> dict[str, Any]:
    """Return real SQLite-backed chart series scoped strictly to freelancer_id."""
    conn = get_db()
    req_rows = conn.execute(
        """
        SELECT status, COUNT(*) AS total
        FROM customization_requests
        WHERE freelancer_id = ?
        GROUP BY status
        """,
        (freelancer_id,),
    ).fetchall()
    quote_rows = conn.execute(
        """
        SELECT status, COUNT(*) AS total
        FROM customization_quotations
        WHERE freelancer_id = ?
        GROUP BY status
        """,
        (freelancer_id,),
    ).fetchall()
    design_rows = conn.execute(
        """
        SELECT
            category,
            SUM(CASE WHEN is_published = 1 THEN 1 ELSE 0 END) AS published_count,
            SUM(CASE WHEN is_published = 0 THEN 1 ELSE 0 END) AS draft_count
        FROM designs
        WHERE freelancer_id = ?
        GROUP BY category
        ORDER BY category ASC
        """,
        (freelancer_id,),
    ).fetchall()

    requests_by_status = _build_request_status_series(req_rows)
    quotations_by_status = _build_quotation_status_series(quote_rows)
    designs_by_category = [
        {
            "category": str(row["category"]),
            "published": int(row["published_count"] or 0),
            "draft": int(row["draft_count"] or 0),
            "total": int(row["published_count"] or 0) + int(row["draft_count"] or 0),
        }
        for row in design_rows
    ]
    return {
        "role": "freelancer",
        "requests_total": sum(item["count"] for item in requests_by_status),
        "requests_by_status": requests_by_status,
        "quotations_total": sum(item["count"] for item in quotations_by_status),
        "quotations_by_status": quotations_by_status,
        "designs_total": sum(item["total"] for item in designs_by_category),
        "designs_by_category": designs_by_category,
    }
