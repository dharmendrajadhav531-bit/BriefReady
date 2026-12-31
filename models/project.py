"""Project, quotation, and message summary queries for dashboards."""

from __future__ import annotations

from database.db import get_db


def get_client_metrics(client_id: int) -> dict[str, int]:
    """Compute real Stage 1 counts for the client dashboard."""
    conn = get_db()
    projects_row = conn.execute(
        "SELECT COUNT(*) AS total FROM projects WHERE client_id = ?",
        (client_id,),
    ).fetchone()
    quotes_row = conn.execute(
        """
        SELECT COUNT(*) AS total
        FROM quotations q
        INNER JOIN projects p ON p.id = q.project_id
        WHERE p.client_id = ? AND q.status = 'pending'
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
    return {
        "projects": int(projects_row["total"]) if projects_row else 0,
        "pending_quotes": int(quotes_row["total"]) if quotes_row else 0,
        "messages": int(messages_row["total"]) if messages_row else 0,
    }


def get_freelancer_metrics(freelancer_id: int) -> dict[str, int]:
    """Compute real Stage 1 counts for the freelancer dashboard."""
    conn = get_db()
    designs_row = conn.execute(
        "SELECT COUNT(*) AS total FROM designs WHERE freelancer_id = ?",
        (freelancer_id,),
    ).fetchone()
    requests_row = conn.execute(
        "SELECT COUNT(*) AS total FROM projects WHERE freelancer_id = ?",
        (freelancer_id,),
    ).fetchone()
    quotes_row = conn.execute(
        "SELECT COUNT(*) AS total FROM quotations WHERE freelancer_id = ? AND status = 'pending'",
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
        "requests": int(requests_row["total"]) if requests_row else 0,
        "pending_quotes": int(quotes_row["total"]) if quotes_row else 0,
        "messages": int(messages_row["total"]) if messages_row else 0,
    }
