"""Freelancer dashboard routes."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, g, render_template

from models.project import get_freelancer_metrics
from models.user import get_freelancer_profile
from routes.auth import role_required
from services.ai_service import get_ai_service_status

freelancer_bp = Blueprint("freelancer", __name__)


@freelancer_bp.route("/freelancer/dashboard")
@role_required("freelancer")
def dashboard() -> Any:
    """Freelancer workspace entry point backed by live SQLite profile & counts."""
    profile = get_freelancer_profile(g.user["id"])
    metrics = get_freelancer_metrics(g.user["id"])
    ai_status = get_ai_service_status()
    return render_template(
        "freelancer_dashboard.html",
        profile=profile,
        metrics=metrics,
        ai_status=ai_status,
    )
