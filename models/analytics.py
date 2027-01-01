"""Comprehensive database-backed analytics for Consumer (10 metrics) and Producer (12 metrics).

All numbers come strictly from authorized SQLite rows belonging to the logged-in user.
Quoted amounts and accepted commitments are clearly separated and NEVER labelled as
money earned, paid, or received.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from database.db import get_db
from services.localization import format_ist_date

VALID_RANGES = ("7d", "30d", "90d", "all")
VALID_GRANULARITIES = ("day", "week", "month")


def _normalize_filters(range_key: str = "all", granularity: str = "month") -> tuple[str, str, str | None]:
    rk = (range_key or "all").strip().lower()
    if rk not in VALID_RANGES:
        rk = "all"
    gr = (granularity or "month").strip().lower()
    if gr not in VALID_GRANULARITIES:
        gr = "month"

    cutoff: str | None = None
    now = datetime.now(timezone.utc)
    if rk == "7d":
        cutoff = (now - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
    elif rk == "30d":
        cutoff = (now - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
    elif rk == "90d":
        cutoff = (now - timedelta(days=90)).strftime("%Y-%m-%d %H:%M:%S")
    return rk, gr, cutoff


def _bucket_expr(column: str, granularity: str) -> str:
    if granularity == "day":
        return f"strftime('%Y-%m-%d', {column})"
    if granularity == "week":
        return f"strftime('%Y-W%W', {column})"
    return f"strftime('%Y-%m', {column})"


def _normalize_request_status(status: str) -> str:
    if status == "submitted":
        return "received"
    if status == "in_review":
        return "reviewing"
    return status


def _request_status_series(rows: list[Any]) -> list[dict[str, Any]]:
    ordered = [
        ("received", "Received"),
        ("reviewing", "Reviewing"),
        ("clarification_needed", "Clarification"),
        ("quoted", "Quoted"),
        ("accepted", "Accepted"),
    ]
    counts: dict[str, int] = {k: 0 for k, _ in ordered}
    for row in rows:
        key = _normalize_request_status(str(row["status"] or ""))
        if key in counts:
            counts[key] += int(row["total"])
    return [{"key": k, "label": label, "count": counts[k]} for k, label in ordered]


def _quote_status_series(rows: list[Any]) -> list[dict[str, Any]]:
    ordered = [
        ("pending", "Pending"),
        ("accepted", "Accepted"),
        ("declined", "Declined"),
        ("superseded", "Revised / Superseded"),
    ]
    counts: dict[str, int] = {k: 0 for k, _ in ordered}
    for row in rows:
        key = str(row["status"] or "")
        if key in counts:
            counts[key] += int(row["total"])
    return [{"key": k, "label": label, "count": counts[k]} for k, label in ordered]


def get_client_analytics(
    client_id: int,
    *,
    range_key: str = "all",
    granularity: str = "month",
) -> dict[str, Any]:
    """Build all 10 Consumer analytics datasets strictly from client_id's records."""
    rk, gr, cutoff = _normalize_filters(range_key, granularity)
    conn = get_db()

    req_date_clause = "AND cr.created_at >= ?" if cutoff else ""
    req_params: list[Any] = [int(client_id)] + ([cutoff] if cutoff else [])

    q_date_clause = "AND cq.created_at >= ?" if cutoff else ""
    q_params: list[Any] = [int(client_id)] + ([cutoff] if cutoff else [])

    # 1. Request status distribution
    req_status_rows = conn.execute(
        f"""
        SELECT cr.status, COUNT(*) AS total
        FROM customization_requests cr
        WHERE cr.client_id = ? {req_date_clause}
        GROUP BY cr.status
        """,
        req_params,
    ).fetchall()
    requests_by_status = _request_status_series(req_status_rows)

    # 2. Requests created over time
    req_bucket = _bucket_expr("cr.created_at", gr)
    req_time_rows = conn.execute(
        f"""
        SELECT {req_bucket} AS bucket, COUNT(*) AS total
        FROM customization_requests cr
        WHERE cr.client_id = ? {req_date_clause}
        GROUP BY bucket
        ORDER BY bucket ASC
        """,
        req_params,
    ).fetchall()
    requests_over_time = [{"label": str(r["bucket"]), "count": int(r["total"])} for r in req_time_rows]

    # 3. Quotations received over time
    q_bucket = _bucket_expr("cq.created_at", gr)
    quote_time_rows = conn.execute(
        f"""
        SELECT {q_bucket} AS bucket, COUNT(*) AS total, COALESCE(SUM(cq.price), 0) AS total_value
        FROM customization_quotations cq
        INNER JOIN customization_requests cr ON cr.id = cq.customization_request_id
        WHERE cr.client_id = ? {q_date_clause}
        GROUP BY bucket
        ORDER BY bucket ASC
        """,
        q_params,
    ).fetchall()
    quotations_over_time = [
        {"label": str(r["bucket"]), "count": int(r["total"]), "quoted_value": round(float(r["total_value"] or 0), 2)}
        for r in quote_time_rows
    ]

    # 4. Accepted vs declined vs pending quotations
    q_status_rows = conn.execute(
        f"""
        SELECT cq.status, COUNT(*) AS total
        FROM customization_quotations cq
        INNER JOIN customization_requests cr ON cr.id = cq.customization_request_id
        WHERE cr.client_id = ? {q_date_clause}
        GROUP BY cq.status
        """,
        q_params,
    ).fetchall()
    quotations_by_status = _quote_status_series(q_status_rows)

    # 5. Quoted price comparison across projects/requests (latest quote per request)
    compare_rows = conn.execute(
        f"""
        SELECT
            cr.id AS request_id,
            d.title AS design_title,
            cq.price,
            cq.currency,
            cq.status,
            cq.version_number,
            cr.design_base_price_snapshot
        FROM customization_quotations cq
        INNER JOIN customization_requests cr ON cr.id = cq.customization_request_id
        INNER JOIN designs d ON d.id = cr.design_id
        WHERE cr.client_id = ? AND cq.is_latest = 1 {q_date_clause}
        ORDER BY cq.price DESC
        LIMIT 12
        """,
        q_params,
    ).fetchall()
    quoted_price_comparison = [
        {
            "label": f"#{r['request_id']} {str(r['design_title'])[:22]}",
            "full_title": str(r["design_title"]),
            "quoted_price": round(float(r["price"]), 2),
            "base_price": round(float(r["design_base_price_snapshot"]), 2),
            "currency": str(r["currency"]),
            "status": str(r["status"]),
            "version": int(r["version_number"]),
        }
        for r in compare_rows
    ]

    # 6. Project progress overview
    proj_rows = conn.execute(
        """
        SELECT id, title, status, progress_percent, updated_at
        FROM projects
        WHERE client_id = ?
        ORDER BY updated_at DESC, id DESC
        LIMIT 10
        """,
        (int(client_id),),
    ).fetchall()
    project_progress = [
        {
            "id": int(r["id"]),
            "title": str(r["title"]),
            "status": str(r["status"]),
            "progress_percent": int(r["progress_percent"] or 0),
            "updated_at": str(r["updated_at"]),
        }
        for r in proj_rows
    ]

    # 7. Requirement readiness history
    rh_clause = "AND created_at >= ?" if cutoff else ""
    rh_rows = conn.execute(
        f"""
        SELECT id, score, overall_status, source, created_at
        FROM readiness_history
        WHERE user_id = ? {rh_clause}
        ORDER BY created_at ASC, id ASC
        LIMIT 30
        """,
        [int(client_id)] + ([cutoff] if cutoff else []),
    ).fetchall()
    readiness_history = [
        {
            "label": format_ist_date(r["created_at"]),
            "score": round(float(r["score"]), 1),
            "overall_status": str(r["overall_status"]),
            "source": str(r["source"]),
        }
        for r in rh_rows
    ]

    # 8. Recent activity timeline (derived from real DB rows)
    activity_items: list[dict[str, Any]] = []
    for r in conn.execute(
        """
        SELECT cr.id, d.title, cr.status, cr.created_at
        FROM customization_requests cr
        INNER JOIN designs d ON d.id = cr.design_id
        WHERE cr.client_id = ?
        ORDER BY cr.created_at DESC LIMIT 5
        """,
        (int(client_id),),
    ).fetchall():
        activity_items.append(
            {
                "type": "request",
                "title": f"Request #{r['id']} for {r['title']}",
                "detail": f"Status: {str(r['status']).replace('_', ' ').title()}",
                "timestamp": str(r["created_at"]),
            }
        )
    for r in conn.execute(
        """
        SELECT cq.id, cq.version_number, cq.price, cq.currency, cq.status, d.title, cq.created_at
        FROM customization_quotations cq
        INNER JOIN customization_requests cr ON cr.id = cq.customization_request_id
        INNER JOIN designs d ON d.id = cr.design_id
        WHERE cr.client_id = ?
        ORDER BY cq.created_at DESC LIMIT 5
        """,
        (int(client_id),),
    ).fetchall():
        activity_items.append(
            {
                "type": "quotation",
                "title": f"Quote v{r['version_number']} — {r['title']}",
                "detail": f"{r['currency']} {float(r['price']):.2f} ({r['status']})",
                "timestamp": str(r["created_at"]),
            }
        )
    activity_items.sort(key=lambda x: x["timestamp"], reverse=True)
    recent_activity = activity_items[:10]

    # 9. Monthly project & request activity
    monthly_req_rows = conn.execute(
        """
        SELECT strftime('%Y-%m', created_at) AS month, COUNT(*) AS requests_count
        FROM customization_requests
        WHERE client_id = ?
        GROUP BY month
        ORDER BY month ASC
        """,
        (int(client_id),),
    ).fetchall()
    monthly_proj_rows = conn.execute(
        """
        SELECT strftime('%Y-%m', created_at) AS month, COUNT(*) AS projects_count
        FROM projects
        WHERE client_id = ?
        GROUP BY month
        ORDER BY month ASC
        """,
        (int(client_id),),
    ).fetchall()
    months_map: dict[str, dict[str, Any]] = {}
    for r in monthly_req_rows:
        m = str(r["month"])
        months_map.setdefault(m, {"label": m, "requests": 0, "projects": 0})["requests"] = int(r["requests_count"])
    for r in monthly_proj_rows:
        m = str(r["month"])
        months_map.setdefault(m, {"label": m, "requests": 0, "projects": 0})["projects"] = int(r["projects_count"])
    monthly_activity = [months_map[k] for k in sorted(months_map.keys())]

    # 10. Spending commitments based ONLY on accepted quotations (clearly labelled, never payments)
    commit_rows = conn.execute(
        """
        SELECT cq.currency, COUNT(*) AS accepted_count, COALESCE(SUM(cq.price), 0) AS committed_total
        FROM customization_quotations cq
        INNER JOIN customization_requests cr ON cr.id = cq.customization_request_id
        WHERE cr.client_id = ? AND cq.status = 'accepted'
        GROUP BY cq.currency
        ORDER BY cq.currency ASC
        """,
        (int(client_id),),
    ).fetchall()
    spending_commitments = [
        {
            "currency": str(r["currency"]),
            "accepted_count": int(r["accepted_count"]),
            "committed_total": round(float(r["committed_total"] or 0), 2),
        }
        for r in commit_rows
    ]

    return {
        "role": "client",
        "filters": {"range": rk, "granularity": gr},
        "timezone": "IST",
        "requests_total": sum(item["count"] for item in requests_by_status),
        "requests_by_status": requests_by_status,
        "requests_over_time": requests_over_time,
        "quotations_total": sum(item["count"] for item in quotations_by_status),
        "quotations_by_status": quotations_by_status,
        "quotations_over_time": quotations_over_time,
        "quoted_price_comparison": quoted_price_comparison,
        "project_progress": project_progress,
        "readiness_history": readiness_history,
        "recent_activity": recent_activity,
        "monthly_activity": monthly_activity,
        "spending_commitments": spending_commitments,
        "financial_disclaimer": (
            "Commitments reflect accepted quotation totals only. BriefReady does not process "
            "or track actual payments, invoices, or disbursed funds."
        ),
    }


def get_freelancer_analytics(
    freelancer_id: int,
    *,
    range_key: str = "all",
    granularity: str = "month",
) -> dict[str, Any]:
    """Build all 12 Producer analytics datasets strictly from freelancer_id's records."""
    rk, gr, cutoff = _normalize_filters(range_key, granularity)
    conn = get_db()

    req_date_clause = "AND cr.created_at >= ?" if cutoff else ""
    req_params: list[Any] = [int(freelancer_id)] + ([cutoff] if cutoff else [])

    q_date_clause = "AND cq.created_at >= ?" if cutoff else ""
    q_params: list[Any] = [int(freelancer_id)] + ([cutoff] if cutoff else [])

    # 1. Incoming requests over time
    req_bucket = _bucket_expr("cr.created_at", gr)
    req_time_rows = conn.execute(
        f"""
        SELECT {req_bucket} AS bucket, COUNT(*) AS total
        FROM customization_requests cr
        WHERE cr.freelancer_id = ? {req_date_clause}
        GROUP BY bucket
        ORDER BY bucket ASC
        """,
        req_params,
    ).fetchall()
    requests_over_time = [{"label": str(r["bucket"]), "count": int(r["total"])} for r in req_time_rows]

    # 2. Request status distribution
    req_status_rows = conn.execute(
        f"""
        SELECT cr.status, COUNT(*) AS total
        FROM customization_requests cr
        WHERE cr.freelancer_id = ? {req_date_clause}
        GROUP BY cr.status
        """,
        req_params,
    ).fetchall()
    requests_by_status = _request_status_series(req_status_rows)

    # 3. Published vs draft designs
    pub_draft_row = conn.execute(
        """
        SELECT
            SUM(CASE WHEN is_published = 1 THEN 1 ELSE 0 END) AS published_count,
            SUM(CASE WHEN is_published = 0 THEN 1 ELSE 0 END) AS draft_count
        FROM designs
        WHERE freelancer_id = ?
        """,
        (int(freelancer_id),),
    ).fetchone()
    published_vs_draft = [
        {"key": "published", "label": "Published", "count": int((pub_draft_row["published_count"] if pub_draft_row else 0) or 0)},
        {"key": "draft", "label": "Draft", "count": int((pub_draft_row["draft_count"] if pub_draft_row else 0) or 0)},
    ]

    # 4. Design category performance (published, draft, request count)
    design_rows = conn.execute(
        """
        SELECT
            d.category,
            SUM(CASE WHEN d.is_published = 1 THEN 1 ELSE 0 END) AS published_count,
            SUM(CASE WHEN d.is_published = 0 THEN 1 ELSE 0 END) AS draft_count,
            (
                SELECT COUNT(*)
                FROM customization_requests cr
                INNER JOIN designs d2 ON d2.id = cr.design_id
                WHERE d2.freelancer_id = d.freelancer_id AND d2.category = d.category
            ) AS requests_count
        FROM designs d
        WHERE d.freelancer_id = ?
        GROUP BY d.category
        ORDER BY d.category ASC
        """,
        (int(freelancer_id),),
    ).fetchall()
    designs_by_category = [
        {
            "category": str(r["category"]),
            "published": int(r["published_count"] or 0),
            "draft": int(r["draft_count"] or 0),
            "requests": int(r["requests_count"] or 0),
            "total": int(r["published_count"] or 0) + int(r["draft_count"] or 0),
        }
        for r in design_rows
    ]

    # 5 & 6. Quotation status breakdown & acceptance rate
    q_status_rows = conn.execute(
        f"""
        SELECT cq.status, COUNT(*) AS total
        FROM customization_quotations cq
        WHERE cq.freelancer_id = ? {q_date_clause}
        GROUP BY cq.status
        """,
        q_params,
    ).fetchall()
    quotations_by_status = _quote_status_series(q_status_rows)
    counts_map = {item["key"]: item["count"] for item in quotations_by_status}
    decided_total = counts_map.get("accepted", 0) + counts_map.get("declined", 0)
    acceptance_rate = round((counts_map.get("accepted", 0) / decided_total) * 100.0, 1) if decided_total > 0 else None

    # 7. Quoted value over time (NOT money earned!)
    q_bucket = _bucket_expr("cq.created_at", gr)
    qval_rows = conn.execute(
        f"""
        SELECT {q_bucket} AS bucket, COUNT(*) AS count, COALESCE(SUM(cq.price), 0) AS quoted_value
        FROM customization_quotations cq
        WHERE cq.freelancer_id = ? {q_date_clause}
        GROUP BY bucket
        ORDER BY bucket ASC
        """,
        q_params,
    ).fetchall()
    quoted_value_over_time = [
        {"label": str(r["bucket"]), "count": int(r["count"]), "quoted_value": round(float(r["quoted_value"] or 0), 2)}
        for r in qval_rows
    ]

    # 8. Average quotation value by currency (strictly quoted value, never earned)
    avg_rows = conn.execute(
        f"""
        SELECT cq.currency, COUNT(*) AS total_quotes, AVG(cq.price) AS avg_price,
               SUM(CASE WHEN cq.status = 'accepted' THEN cq.price ELSE 0 END) AS accepted_committed
        FROM customization_quotations cq
        WHERE cq.freelancer_id = ? {q_date_clause}
        GROUP BY cq.currency
        ORDER BY cq.currency ASC
        """,
        q_params,
    ).fetchall()
    average_quote_by_currency = [
        {
            "currency": str(r["currency"]),
            "total_quotes": int(r["total_quotes"]),
            "avg_quoted_value": round(float(r["avg_price"] or 0), 2),
            "accepted_committed_value": round(float(r["accepted_committed"] or 0), 2),
        }
        for r in avg_rows
    ]

    # 9. Response & delivery performance ONLY from reliable DB timestamps
    resp_rows = conn.execute(
        """
        SELECT
            (julianday(MIN(cq.created_at)) - julianday(cr.created_at)) * 24.0 AS hours_to_first_quote,
            MIN(cq.delivery_days) AS quoted_delivery_days
        FROM customization_requests cr
        INNER JOIN customization_quotations cq ON cq.customization_request_id = cr.id
        WHERE cr.freelancer_id = ?
        GROUP BY cr.id
        """,
        (int(freelancer_id),),
    ).fetchall()
    valid_hours = [float(r["hours_to_first_quote"]) for r in resp_rows if r["hours_to_first_quote"] is not None and float(r["hours_to_first_quote"]) >= 0]
    valid_days = [int(r["quoted_delivery_days"]) for r in resp_rows if r["quoted_delivery_days"] is not None]
    performance_metrics = {
        "avg_hours_to_first_quote": round(sum(valid_hours) / len(valid_hours), 1) if valid_hours else None,
        "quoted_request_sample_size": len(valid_hours),
        "avg_estimated_delivery_days": round(sum(valid_days) / len(valid_days), 1) if valid_days else None,
        "note": "Calculated strictly from stored request-to-first-quotation UTC timestamps.",
    }

    # 10. Most requested design categories
    top_cat_rows = conn.execute(
        f"""
        SELECT d.category, COUNT(*) AS total
        FROM customization_requests cr
        INNER JOIN designs d ON d.id = cr.design_id
        WHERE cr.freelancer_id = ? {req_date_clause}
        GROUP BY d.category
        ORDER BY total DESC, d.category ASC
        """,
        req_params,
    ).fetchall()
    most_requested_categories = [
        {"category": str(r["category"]), "count": int(r["total"])}
        for r in top_cat_rows
    ]

    # 11. Recent client activity
    recent_client_activity: list[dict[str, Any]] = []
    for r in conn.execute(
        """
        SELECT cr.id, d.title, COALESCE(cu.full_name, 'Guest Client') AS client_name, cr.status, cr.created_at
        FROM customization_requests cr
        INNER JOIN designs d ON d.id = cr.design_id
        LEFT JOIN users cu ON cu.id = cr.client_id
        WHERE cr.freelancer_id = ?
        ORDER BY cr.created_at DESC LIMIT 6
        """,
        (int(freelancer_id),),
    ).fetchall():
        recent_client_activity.append(
            {
                "type": "request",
                "title": f"{r['client_name']} requested {r['title']}",
                "detail": f"Request #{r['id']} · {str(r['status']).replace('_', ' ').title()}",
                "timestamp": str(r["created_at"]),
            }
        )
    for r in conn.execute(
        """
        SELECT cq.id, cq.version_number, cq.status, cq.responded_at, d.title, COALESCE(cu.full_name, 'Client') AS client_name
        FROM customization_quotations cq
        INNER JOIN customization_requests cr ON cr.id = cq.customization_request_id
        INNER JOIN designs d ON d.id = cr.design_id
        LEFT JOIN users cu ON cu.id = cr.client_id
        WHERE cq.freelancer_id = ? AND cq.responded_at IS NOT NULL
        ORDER BY cq.responded_at DESC LIMIT 4
        """,
        (int(freelancer_id),),
    ).fetchall():
        recent_client_activity.append(
            {
                "type": "decision",
                "title": f"{r['client_name']} {r['status']} Quote v{r['version_number']}",
                "detail": str(r["title"]),
                "timestamp": str(r["responded_at"]),
            }
        )
    recent_client_activity.sort(key=lambda x: x["timestamp"], reverse=True)

    # 12. Project workload & progress
    workload_rows = conn.execute(
        """
        SELECT id, title, status, progress_percent, target_delivery_days, updated_at
        FROM projects
        WHERE freelancer_id = ?
        ORDER BY updated_at DESC, id DESC
        LIMIT 10
        """,
        (int(freelancer_id),),
    ).fetchall()
    project_workload = [
        {
            "id": int(r["id"]),
            "title": str(r["title"]),
            "status": str(r["status"]),
            "progress_percent": int(r["progress_percent"] or 0),
            "target_delivery_days": r["target_delivery_days"],
            "updated_at": str(r["updated_at"]),
        }
        for r in workload_rows
    ]

    return {
        "role": "freelancer",
        "filters": {"range": rk, "granularity": gr},
        "timezone": "IST",
        "requests_total": sum(item["count"] for item in requests_by_status),
        "requests_over_time": requests_over_time,
        "requests_by_status": requests_by_status,
        "designs_total": sum(item["total"] for item in designs_by_category),
        "published_vs_draft": published_vs_draft,
        "designs_by_category": designs_by_category,
        "quotations_total": sum(item["count"] for item in quotations_by_status),
        "quotations_by_status": quotations_by_status,
        "acceptance_rate_percent": acceptance_rate,
        "decided_quotations_count": decided_total,
        "quoted_value_over_time": quoted_value_over_time,
        "average_quote_by_currency": average_quote_by_currency,
        "performance_metrics": performance_metrics,
        "most_requested_categories": most_requested_categories,
        "recent_client_activity": recent_client_activity[:10],
        "project_workload": project_workload,
        "financial_disclaimer": (
            "Quoted values and accepted commitments are NOT revenue earned or payments received. "
            "BriefReady does not process payments."
        ),
    }
