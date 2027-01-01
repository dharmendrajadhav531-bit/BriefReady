"""Two separate contextual AI assistant endpoints (Client & Freelancer)."""

from __future__ import annotations

import json
from typing import Any

from flask import Blueprint, g, jsonify, request

from database.db import get_db
from models.customization import get_customization_request_by_id
from models.quotation import list_quotations_for_request
from models.requirement import get_scope_diff_for_request, list_requirements
from routes.auth import login_required, role_required, validate_csrf_token
from services.ai.assistants import run_client_assistant, run_freelancer_assistant

assistants_bp = Blueprint("assistants", __name__)


def _save_turn(
    user_id: int,
    role_scope: str,
    context_type: str,
    context_id: int | None,
    sender: str,
    body: str,
    metadata: dict[str, Any] | None = None,
) -> None:
    conn = get_db()
    conn.execute(
        """
        INSERT INTO assistant_messages (
            user_id, role_scope, context_type, context_id, sender, body, metadata_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            int(user_id),
            role_scope,
            context_type,
            int(context_id) if context_id is not None else None,
            sender,
            body[:4000],
            json.dumps(metadata or {}),
        ),
    )
    conn.commit()


def _load_authorized_request_context(request_id: int, user_id: int, expected_role: str) -> tuple[dict[str, Any] | None, str | None]:
    record = get_customization_request_by_id(int(request_id))
    if record is None:
        return None, "not_found"
    if expected_role == "client":
        if record.get("client_id") is None or int(record["client_id"]) != int(user_id):
            return None, "forbidden"
    else:
        if int(record["freelancer_id"]) != int(user_id):
            return None, "forbidden"
    quotations = list_quotations_for_request(int(request_id))
    ctx = {
        "request_record": record,
        "design_title": record.get("design_title"),
        "analysis": record.get("analysis"),
        "requirements": list_requirements(int(request_id)),
        "scope_diff": get_scope_diff_for_request(int(request_id)),
        "latest_quote": quotations[0] if quotations else None,
    }
    return ctx, None


@assistants_bp.route("/api/assistant/client", methods=["POST"])
@role_required("client")
def client_assistant_api() -> Any:
    payload = request.get_json(silent=True) or {}
    if not validate_csrf_token(request.headers.get("X-CSRF-Token") or payload.get("csrf_token")):
        return jsonify({"error": "csrf_error", "message": "Invalid or missing CSRF token."}), 403

    prompt = str(payload.get("prompt") or "").strip()
    if not prompt:
        return jsonify({"error": "validation_error", "message": "Please enter a question for the assistant."}), 400
    if len(prompt) > 2000:
        return jsonify({"error": "validation_error", "message": "Prompt must be 2,000 characters or fewer."}), 400

    req_id_raw = payload.get("request_id")
    ctx: dict[str, Any] = {}
    context_type = "general"
    context_id: int | None = None
    if req_id_raw not in (None, ""):
        try:
            req_id = int(req_id_raw)
        except (ValueError, TypeError):
            return jsonify({"error": "validation_error", "message": "Invalid request_id."}), 400
        loaded, err = _load_authorized_request_context(req_id, g.user["id"], "client")
        if err == "not_found":
            return jsonify({"error": "not_found", "message": "Request not found."}), 404
        if err == "forbidden":
            return jsonify({"error": "forbidden", "message": "Not authorized to query this request."}), 403
        ctx = loaded or {}
        context_type = "request"
        context_id = req_id

    result = run_client_assistant(prompt, context=ctx)
    _save_turn(g.user["id"], "client", context_type, context_id, "user", prompt)
    _save_turn(g.user["id"], "client", context_type, context_id, "assistant", result["message"], {"title": result["title"]})
    return jsonify(result), 200


@assistants_bp.route("/api/assistant/freelancer", methods=["POST"])
@role_required("freelancer")
def freelancer_assistant_api() -> Any:
    payload = request.get_json(silent=True) or {}
    if not validate_csrf_token(request.headers.get("X-CSRF-Token") or payload.get("csrf_token")):
        return jsonify({"error": "csrf_error", "message": "Invalid or missing CSRF token."}), 403

    prompt = str(payload.get("prompt") or "").strip()
    if not prompt:
        return jsonify({"error": "validation_error", "message": "Please enter a question for the assistant."}), 400
    if len(prompt) > 2000:
        return jsonify({"error": "validation_error", "message": "Prompt must be 2,000 characters or fewer."}), 400

    req_id_raw = payload.get("request_id")
    ctx: dict[str, Any] = {}
    context_type = "general"
    context_id: int | None = None
    if req_id_raw not in (None, ""):
        try:
            req_id = int(req_id_raw)
        except (ValueError, TypeError):
            return jsonify({"error": "validation_error", "message": "Invalid request_id."}), 400
        loaded, err = _load_authorized_request_context(req_id, g.user["id"], "freelancer")
        if err == "not_found":
            return jsonify({"error": "not_found", "message": "Request not found."}), 404
        if err == "forbidden":
            return jsonify({"error": "forbidden", "message": "Not authorized to query this request."}), 403
        ctx = loaded or {}
        context_type = "request"
        context_id = req_id

    result = run_freelancer_assistant(prompt, context=ctx)
    _save_turn(g.user["id"], "freelancer", context_type, context_id, "user", prompt)
    _save_turn(g.user["id"], "freelancer", context_type, context_id, "assistant", result["message"], {"title": result["title"]})
    return jsonify(result), 200


@assistants_bp.route("/api/assistant/history", methods=["GET"])
@login_required
def assistant_history_api() -> Any:
    role_scope = g.user["role"]
    req_id_raw = request.args.get("request_id")
    conn = get_db()
    if req_id_raw and req_id_raw.isdigit():
        rows = conn.execute(
            """
            SELECT id, sender, body, metadata_json, created_at
            FROM assistant_messages
            WHERE user_id = ? AND role_scope = ? AND context_type = 'request' AND context_id = ?
            ORDER BY id ASC LIMIT 50
            """,
            (int(g.user["id"]), role_scope, int(req_id_raw)),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT id, sender, body, metadata_json, created_at
            FROM assistant_messages
            WHERE user_id = ? AND role_scope = ? AND context_type = 'general'
            ORDER BY id ASC LIMIT 50
            """,
            (int(g.user["id"]), role_scope),
        ).fetchall()
    return jsonify({"messages": [dict(r) for r in rows]}), 200
