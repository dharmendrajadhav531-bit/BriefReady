"""Requirement clarification page and JSON API routes."""

from __future__ import annotations

import logging
from typing import Any

from flask import Blueprint, g, jsonify, render_template, request

from models.project import record_readiness_snapshot
from services.ai_service import (
    MAX_REQUEST_LENGTH,
    AIServiceError,
    clarify_project_requirements,
    get_ai_service_status,
)

clarify_bp = Blueprint("clarify", __name__)
logger = logging.getLogger(__name__)


@clarify_bp.route("/clarify", methods=["GET"])
def clarify_page() -> Any:
    """Render the dedicated AI Requirement Clarification workspace."""
    ai_status = get_ai_service_status()
    return render_template(
        "clarify.html",
        ai_status=ai_status,
        max_request_length=MAX_REQUEST_LENGTH,
    )


@clarify_bp.route("/api/ai/clarify", methods=["POST"])
def clarify_api() -> Any:
    """Analyze a client's raw website request and return structured JSON."""
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return (
            jsonify(
                {
                    "error": "invalid_payload",
                    "message": "Send a JSON body containing a 'request' text field.",
                }
            ),
            400,
        )

    raw_request = payload.get("request")
    if raw_request is None:
        # Accept 'raw_idea' as a compatible alias for internal callers.
        raw_request = payload.get("raw_idea")

    if not isinstance(raw_request, str):
        return (
            jsonify(
                {
                    "error": "invalid_request",
                    "message": "The 'request' field must be a string describing your website idea.",
                }
            ),
            400,
        )

    design_context = payload.get("design_context")
    if design_context is not None and not isinstance(design_context, dict):
        return (
            jsonify(
                {
                    "error": "invalid_design_context",
                    "message": "Optional 'design_context' must be a JSON object.",
                }
            ),
            400,
        )

    try:
        result = clarify_project_requirements(
            raw_idea=raw_request,
            design_context=design_context,
        )
        if g.get("user") is not None and result.get("readiness_indicator"):
            record_readiness_snapshot(
                result["readiness_indicator"],
                user_id=int(g.user["id"]),
                source="clarify",
            )
    except ValueError as exc:
        return (
            jsonify(
                {
                    "error": "validation_error",
                    "message": str(exc),
                }
            ),
            400,
        )
    except AIServiceError as exc:
        logger.warning("AI service error during clarification: %s", exc)
        return (
            jsonify(
                {
                    "error": "ai_service_error",
                    "message": str(exc),
                }
            ),
            503,
        )
    except Exception:
        logger.exception("Unexpected error during requirement clarification.")
        return (
            jsonify(
                {
                    "error": "internal_error",
                    "message": "Unable to analyze the request right now. Please try again.",
                }
            ),
            500,
        )

    return jsonify(result), 200
