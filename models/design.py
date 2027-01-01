"""Design catalog and freelancer listing management helpers."""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
from typing import Any

from database.db import get_db

DESIGN_CATEGORIES = (
    "Business",
    "Portfolio",
    "E-commerce",
    "Restaurant",
    "Agency",
    "SaaS",
)


def _parse_json_list(raw_value: Any) -> list[str]:
    if not raw_value:
        return []
    if isinstance(raw_value, list):
        return [str(item) for item in raw_value if str(item).strip()]
    try:
        parsed = json.loads(str(raw_value))
        if isinstance(parsed, list):
            return [str(item) for item in parsed if str(item).strip()]
    except (ValueError, TypeError):
        pass
    return []


def _parse_skills(raw_skills: str | None) -> list[str]:
    if not raw_skills:
        return []
    return [skill.strip() for skill in raw_skills.split(",") if skill.strip()]


def parse_line_or_comma_list(raw_text: str | None) -> list[str]:
    """Split a textarea or comma-separated input into clean unique items."""
    if not raw_text:
        return []
    parts = re.split(r"[\r\n,]+", raw_text)
    cleaned: list[str] = []
    seen: set[str] = set()
    for part in parts:
        item = part.strip()
        if item and item.lower() not in seen:
            seen.add(item.lower())
            cleaned.append(item)
    return cleaned


def _slugify(title: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "design"
    return f"{base[:48]}-{secrets.token_hex(4)}"


def _format_design_row(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["included_pages"] = _parse_json_list(data.get("included_pages"))
    data["features"] = _parse_json_list(data.get("features"))
    data["technologies"] = _parse_json_list(data.get("technologies"))
    data["skills_list"] = _parse_skills(data.get("freelancer_skills"))
    data["is_demo"] = bool(data.get("is_demo"))
    data["is_published"] = bool(data.get("is_published"))
    return data


def list_published_designs(
    search: str = "",
    category: str = "",
    max_price: float | None = None,
    min_price: float | None = None,
    skill: str = "",
    technology: str = "",
    sort: str = "newest",
) -> list[dict[str, Any]]:
    """Query published designs with optional parameterized filters."""
    clauses = ["d.is_published = 1"]
    params: list[Any] = []

    if search:
        like_term = f"%{search.strip()}%"
        clauses.append(
            "(d.title LIKE ? OR d.summary LIKE ? OR d.category LIKE ? "
            "OR u.full_name LIKE ? OR COALESCE(fp.skills, '') LIKE ? "
            "OR COALESCE(d.technologies, '') LIKE ?)"
        )
        params.extend([like_term, like_term, like_term, like_term, like_term, like_term])

    if category and category in DESIGN_CATEGORIES:
        clauses.append("d.category = ?")
        params.append(category)

    if skill and skill.strip():
        clauses.append("COALESCE(fp.skills, '') LIKE ?")
        params.append(f"%{skill.strip()}%")

    if technology and technology.strip():
        clauses.append("COALESCE(d.technologies, '') LIKE ?")
        params.append(f"%{technology.strip()}%")

    if min_price is not None and min_price >= 0:
        clauses.append("d.base_price >= ?")
        params.append(min_price)

    if max_price is not None and max_price >= 0:
        clauses.append("d.base_price <= ?")
        params.append(max_price)

    order_map = {
        "newest": "d.created_at DESC, d.id DESC",
        "price_asc": "d.base_price ASC, d.id ASC",
        "price_desc": "d.base_price DESC, d.id DESC",
        "fastest": "d.delivery_days ASC, d.id ASC",
    }
    order_sql = order_map.get(sort, "d.created_at DESC, d.id DESC")

    where_sql = " AND ".join(clauses)
    conn = get_db()
    rows = conn.execute(
        f"""
        SELECT
            d.id,
            d.freelancer_id,
            d.title,
            d.slug,
            d.category,
            d.summary,
            d.description,
            d.included_pages,
            d.features,
            d.technologies,
            d.preview_image,
            d.demo_url,
            d.base_price,
            d.currency,
            d.delivery_days,
            d.is_published,
            d.is_demo,
            d.created_at,
            u.full_name AS freelancer_name,
            COALESCE(fp.headline, '') AS freelancer_headline,
            COALESCE(fp.skills, '') AS freelancer_skills,
            COALESCE(fp.availability, 'open') AS freelancer_availability
        FROM designs d
        INNER JOIN users u ON u.id = d.freelancer_id
        LEFT JOIN freelancer_profiles fp ON fp.user_id = u.id
        WHERE {where_sql}
        ORDER BY {order_sql}
        """,
        params,
    ).fetchall()
    return [_format_design_row(row) for row in rows]


def get_published_design_by_id(design_id: int) -> dict[str, Any] | None:
    """Fetch a single published design with full freelancer details."""
    conn = get_db()
    row = conn.execute(
        """
        SELECT
            d.id,
            d.freelancer_id,
            d.title,
            d.slug,
            d.category,
            d.summary,
            d.description,
            d.included_pages,
            d.features,
            d.technologies,
            d.preview_image,
            d.demo_url,
            d.base_price,
            d.currency,
            d.delivery_days,
            d.is_published,
            d.is_demo,
            d.created_at,
            u.full_name AS freelancer_name,
            COALESCE(fp.headline, '') AS freelancer_headline,
            COALESCE(fp.bio, '') AS freelancer_bio,
            COALESCE(fp.skills, '') AS freelancer_skills,
            COALESCE(fp.technologies, '') AS freelancer_technologies,
            COALESCE(fp.experience, '') AS freelancer_experience,
            COALESCE(fp.portfolio_url, '') AS freelancer_portfolio_url,
            COALESCE(fp.availability, 'open') AS freelancer_availability
        FROM designs d
        INNER JOIN users u ON u.id = d.freelancer_id
        LEFT JOIN freelancer_profiles fp ON fp.user_id = u.id
        WHERE d.id = ? AND d.is_published = 1
        """,
        (design_id,),
    ).fetchone()
    return _format_design_row(row) if row is not None else None


def get_design_by_id_for_owner(design_id: int) -> dict[str, Any] | None:
    """Fetch any design (published or unpublished) so routes can check ownership cleanly."""
    conn = get_db()
    row = conn.execute(
        """
        SELECT
            d.*,
            u.full_name AS freelancer_name
        FROM designs d
        INNER JOIN users u ON u.id = d.freelancer_id
        WHERE d.id = ?
        """,
        (design_id,),
    ).fetchone()
    return _format_design_row(row) if row is not None else None


def list_designs_for_freelancer(freelancer_id: int) -> list[dict[str, Any]]:
    """Return all designs (published and draft) owned by a specific freelancer."""
    conn = get_db()
    rows = conn.execute(
        """
        SELECT
            d.*,
            u.full_name AS freelancer_name,
            (SELECT COUNT(*) FROM customization_requests cr WHERE cr.design_id = d.id) AS request_count
        FROM designs d
        INNER JOIN users u ON u.id = d.freelancer_id
        WHERE d.freelancer_id = ?
        ORDER BY d.updated_at DESC, d.id DESC
        """,
        (freelancer_id,),
    ).fetchall()
    return [_format_design_row(row) for row in rows]


def create_design(
    freelancer_id: int,
    title: str,
    category: str,
    summary: str,
    description: str,
    included_pages: list[str],
    features: list[str],
    technologies: list[str],
    preview_image: str,
    base_price: float,
    currency: str = "INR",
    delivery_days: int = 14,
    is_published: bool = False,
    demo_url: str = "",
) -> dict[str, Any]:
    """Create a new freelancer-owned design listing."""
    conn = get_db()
    cursor = conn.execute(
        """
        INSERT INTO designs (
            freelancer_id, title, slug, category, summary, description,
            included_pages, features, technologies, preview_image, demo_url,
            base_price, currency, delivery_days, is_published, is_demo
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
        """,
        (
            int(freelancer_id),
            title.strip(),
            _slugify(title),
            category.strip(),
            summary.strip(),
            description.strip(),
            json.dumps(included_pages),
            json.dumps(features),
            json.dumps(technologies),
            preview_image.strip(),
            (demo_url or "").strip(),
            float(base_price),
            (currency or "INR").strip().upper(),
            int(delivery_days),
            1 if is_published else 0,
        ),
    )
    conn.commit()
    created = get_design_by_id_for_owner(int(cursor.lastrowid))
    if created is None:
        raise RuntimeError("Failed to retrieve newly created design.")
    return created


def update_design(
    design_id: int,
    freelancer_id: int,
    title: str,
    category: str,
    summary: str,
    description: str,
    included_pages: list[str],
    features: list[str],
    technologies: list[str],
    base_price: float,
    currency: str,
    delivery_days: int,
    is_published: bool,
    preview_image: str | None = None,
    demo_url: str = "",
) -> dict[str, Any] | None:
    """Update a design strictly scoped to its owning freelancer."""
    conn = get_db()
    if preview_image is not None:
        conn.execute(
            """
            UPDATE designs SET
                title = ?,
                category = ?,
                summary = ?,
                description = ?,
                included_pages = ?,
                features = ?,
                technologies = ?,
                preview_image = ?,
                demo_url = ?,
                base_price = ?,
                currency = ?,
                delivery_days = ?,
                is_published = ?,
                updated_at = datetime('now')
            WHERE id = ? AND freelancer_id = ?
            """,
            (
                title.strip(),
                category.strip(),
                summary.strip(),
                description.strip(),
                json.dumps(included_pages),
                json.dumps(features),
                json.dumps(technologies),
                preview_image.strip(),
                (demo_url or "").strip(),
                float(base_price),
                (currency or "INR").strip().upper(),
                int(delivery_days),
                1 if is_published else 0,
                int(design_id),
                int(freelancer_id),
            ),
        )
    else:
        conn.execute(
            """
            UPDATE designs SET
                title = ?,
                category = ?,
                summary = ?,
                description = ?,
                included_pages = ?,
                features = ?,
                technologies = ?,
                demo_url = ?,
                base_price = ?,
                currency = ?,
                delivery_days = ?,
                is_published = ?,
                updated_at = datetime('now')
            WHERE id = ? AND freelancer_id = ?
            """,
            (
                title.strip(),
                category.strip(),
                summary.strip(),
                description.strip(),
                json.dumps(included_pages),
                json.dumps(features),
                json.dumps(technologies),
                (demo_url or "").strip(),
                float(base_price),
                (currency or "INR").strip().upper(),
                int(delivery_days),
                1 if is_published else 0,
                int(design_id),
                int(freelancer_id),
            ),
        )
    conn.commit()
    return get_design_by_id_for_owner(design_id)


def set_design_published(design_id: int, freelancer_id: int, is_published: bool) -> bool:
    """Publish or unpublish a design owned by freelancer_id."""
    conn = get_db()
    cursor = conn.execute(
        """
        UPDATE designs
        SET is_published = ?, updated_at = datetime('now')
        WHERE id = ? AND freelancer_id = ?
        """,
        (1 if is_published else 0, int(design_id), int(freelancer_id)),
    )
    conn.commit()
    return cursor.rowcount > 0


def delete_design(design_id: int, freelancer_id: int) -> bool:
    """Delete a design owned by freelancer_id."""
    conn = get_db()
    cursor = conn.execute(
        "DELETE FROM designs WHERE id = ? AND freelancer_id = ?",
        (int(design_id), int(freelancer_id)),
    )
    conn.commit()
    return cursor.rowcount > 0


def count_published_designs() -> int:
    """Return total number of published designs in the catalog."""
    conn = get_db()
    row = conn.execute(
        "SELECT COUNT(*) AS total FROM designs WHERE is_published = 1"
    ).fetchone()
    return int(row["total"]) if row else 0
