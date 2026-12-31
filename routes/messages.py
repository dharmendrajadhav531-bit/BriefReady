"""Messages blueprint (modular entry point for Stage 2+ collaboration chat)."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, g, jsonify

from routes.auth import login_required

messages_bp = Blueprint("messages", __name__, url_prefix="/messages")


@messages_bp.route("/", methods=["GET"])
@login_required
def list_messages() -> Any:
    """Return honest Stage 1 readiness metadata for the messaging module."""
    return (
        jsonify(
            {
                "module": "messages",
                "status": "stage_1_foundation",
                "message": (
                    "Client-freelancer messaging threads and quotation discussions are scheduled "
                    "for a future stage. The SQLite messages table is initialized and ready."
                ),
                "user_role": g.user["role"],
            }
        ),
        200,
    )
