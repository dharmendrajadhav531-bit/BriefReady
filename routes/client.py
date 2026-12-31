"""Client dashboard and design-discovery routes."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, g, render_template, request

from models.design import DESIGN_CATEGORIES, count_published_designs, list_published_designs
from models.project import get_client_metrics
from routes.auth import role_required
from services.ai_service import get_ai_service_status

client_bp = Blueprint("client", __name__)


@client_bp.route("/client/dashboard")
@role_required("client")
def dashboard() -> Any:
    """Client workspace entry point backed by live SQLite counts."""
    metrics = get_client_metrics(g.user["id"])
    catalog_count = count_published_designs()
    ai_status = get_ai_service_status()
    return render_template(
        "client_dashboard.html",
        metrics=metrics,
        catalog_count=catalog_count,
        ai_status=ai_status,
    )


@client_bp.route("/explore")
def explore_designs() -> Any:
    """Public design catalog page wired to SQLite query filters."""
    search = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "").strip()
    sort = (request.args.get("sort") or "newest").strip()
    raw_max_price = (request.args.get("max_price") or "").strip()

    max_price: float | None = None
    filter_error: str | None = None
    if raw_max_price:
        try:
            parsed = float(raw_max_price)
            if parsed < 0:
                filter_error = "Maximum budget cannot be negative."
            else:
                max_price = parsed
        except ValueError:
            filter_error = "Please enter a valid number for maximum budget."

    designs = list_published_designs(
        search=search,
        category=category,
        max_price=max_price,
        sort=sort,
    )
    total_catalog = count_published_designs()

    return render_template(
        "explore_designs.html",
        designs=designs,
        categories=DESIGN_CATEGORIES,
        total_catalog=total_catalog,
        filters={
            "q": search,
            "category": category,
            "max_price": raw_max_price,
            "sort": sort,
        },
        filter_error=filter_error,
    )
