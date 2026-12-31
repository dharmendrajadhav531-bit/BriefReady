"""Projects blueprint (modular entry point for Stage 2+ project workflows)."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, g, jsonify

from routes.auth import login_required
from services.ai_service import get_ai_service_status

projects_bp = Blueprint("projects", __name__, url_prefix="/projects")


@projects_bp.route("/", methods=["GET"])
@login_required
def list_projects() -> Any:
    """Return honest Stage 1 readiness metadata for the projects module."""
    return (
        jsonify(
            {
                "module": "projects",
                "status": "stage_1_foundation",
                "message": (
                    "The projects and AI requirement-clarification workflow is scheduled "
                    "for the next development stage. The SQLite schema is initialized and ready."
                ),
                "user_role": g.user["role"],
                "ai_service": get_ai_service_status(),
            }
        ),
        200,
    )
