"""Project, customization, quotation, and message summary queries for dashboards."""

from __future__ import annotations

from database.db import get_db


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
        "messages": int(messages_row["total"]) if messages_row else 0,
        "customizations": int(customizations_row["total"]) if customizations_row else 0,
    }


def get_freelancer_metrics(freelancer_id: int) -> dict[str, int]:
    """Compute live Stage 4 counts for the freelancer dashboard."""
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
