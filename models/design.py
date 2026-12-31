"""Design catalog data-access helpers."""

from __future__ import annotations

from typing import Any

from database.db import get_db

DESIGN_CATEGORIES = (
    "SaaS & Startups",
    "Portfolio & Personal",
    "E-commerce",
    "Agency & Studio",
    "Hospitality & Local",
    "Education & EdTech",
)


def list_published_designs(
    search: str = "",
    category: str = "",
    max_price: float | None = None,
    sort: str = "newest",
) -> list[dict[str, Any]]:
    """Query published designs with optional parameterized filters."""
    clauses = ["d.is_published = 1"]
    params: list[Any] = []

    if search:
        like_term = f"%{search.strip()}%"
        clauses.append("(d.title LIKE ? OR d.summary LIKE ? OR u.full_name LIKE ?)")
        params.extend([like_term, like_term, like_term])

    if category and category in DESIGN_CATEGORIES:
        clauses.append("d.category = ?")
        params.append(category)

    if max_price is not None and max_price >= 0:
        clauses.append("d.base_price <= ?")
        params.append(max_price)

    order_map = {
        "newest": "d.created_at DESC",
        "price_asc": "d.base_price ASC",
        "price_desc": "d.base_price DESC",
        "fastest": "d.delivery_days ASC",
    }
    order_sql = order_map.get(sort, "d.created_at DESC")

    where_sql = " AND ".join(clauses)
    conn = get_db()
    rows = conn.execute(
        f"""
        SELECT
            d.id,
            d.title,
            d.slug,
            d.category,
            d.summary,
            d.preview_image,
            d.demo_url,
            d.base_price,
            d.currency,
            d.delivery_days,
            d.created_at,
            u.full_name AS freelancer_name
        FROM designs d
        INNER JOIN users u ON u.id = d.freelancer_id
        WHERE {where_sql}
        ORDER BY {order_sql}
        """,
        params,
    ).fetchall()
    return [dict(row) for row in rows]


def count_designs_for_freelancer(freelancer_id: int) -> int:
    """Return total designs uploaded by a given freelancer."""
    conn = get_db()
    row = conn.execute(
        "SELECT COUNT(*) AS total FROM designs WHERE freelancer_id = ?",
        (freelancer_id,),
    ).fetchone()
    return int(row["total"]) if row else 0


def count_published_designs() -> int:
    """Return total number of published designs in the catalog."""
    conn = get_db()
    row = conn.execute(
        "SELECT COUNT(*) AS total FROM designs WHERE is_published = 1"
    ).fetchone()
    return int(row["total"]) if row else 0
