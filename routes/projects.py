"""Projects blueprint reserved for future end-to-end project workspace workflows."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, g, jsonify

from routes.auth import login_required
from services.ai_service import get_ai_service_status

projects_bp = Blueprint("projects", __name__, url_prefix="/projects")


@projects_bp.route("/", methods=["GET"])
@login_required
def list_projects() -> Any:
    """Return status metadata for the upcoming projects module."""
    return (
        jsonify(
            {
                "module": "projects",
                "status": "planned",
                "message": (
                    "Standalone project tracking is not implemented yet. Design customization, "
                    "requirement clarification, and quotations are live."
                ),
                "user_role": g.user["role"],
                "ai_service": get_ai_service_status(),
            }
        ),
        200,
    )
