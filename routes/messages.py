"""Messages blueprint reserved for future client-freelancer chat threads."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, g, jsonify

from routes.auth import login_required

messages_bp = Blueprint("messages", __name__, url_prefix="/messages")


@messages_bp.route("/", methods=["GET"])
@login_required
def list_messages() -> Any:
    """Return status metadata for the upcoming messaging module."""
    return (
        jsonify(
            {
                "module": "messages",
                "status": "planned",
                "message": (
                    "Client-freelancer messaging threads are not implemented yet. "
                    "The SQLite messages table is initialized."
                ),
                "user_role": g.user["role"],
            }
        ),
        200,
    )
