"""WhatsApp-style project messaging blueprint with secure attachments and polling."""

from __future__ import annotations

from typing import Any

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)

from models.customization import get_customization_request_by_id
from models.messaging import (
    count_total_unread_messages,
    get_attachment_for_user,
    get_conversation_by_id,
    get_or_create_conversation,
    list_conversations_for_user,
    list_messages,
    mark_conversation_read,
    send_conversation_message,
    user_can_access_conversation,
)
from models.notification import create_notification
from models.project import get_project_by_id, user_can_access_project
from routes.auth import login_required, validate_csrf_token
from services.uploads import resolve_private_attachment_path, save_private_attachment

messages_bp = Blueprint("messages", __name__)


def _other_participant_id(conversation: dict[str, Any], current_user_id: int) -> int:
    if int(conversation["client_id"]) == int(current_user_id):
        return int(conversation["freelancer_id"])
    return int(conversation["client_id"])


@messages_bp.route("/messages/", methods=["GET"])
@messages_bp.route("/messages/<int:conversation_id>", methods=["GET"])
@login_required
def inbox(conversation_id: int | None = None) -> Any:
    search = (request.args.get("q") or "").strip()
    conversations = list_conversations_for_user(g.user["id"], search=search)

    active_conv = None
    active_messages: list[dict[str, Any]] = []
    has_more = False

    if conversation_id is not None:
        active_conv = get_conversation_by_id(conversation_id)
        if active_conv is None:
            abort(404)
        if not user_can_access_conversation(active_conv, g.user["id"]):
            abort(403)
    elif conversations:
        active_conv = get_conversation_by_id(int(conversations[0]["id"]))

    if active_conv is not None:
        mark_conversation_read(int(active_conv["id"]), g.user["id"])
        active_messages, has_more = list_messages(int(active_conv["id"]), limit=40)
        # Refresh unread counts after marking active conversation as read
        conversations = list_conversations_for_user(g.user["id"], search=search)

    return render_template(
        "messages.html",
        conversations=conversations,
        active_conversation=active_conv,
        messages=active_messages,
        has_more=has_more,
        search=search,
    )


@messages_bp.route("/messages/start/request/<int:request_id>", methods=["GET", "POST"])
@login_required
def start_for_request(request_id: int) -> Any:
    record = get_customization_request_by_id(request_id)
    if record is None:
        abort(404)
    if record.get("client_id") is None:
        flash("Guest requests cannot open direct messaging. Sign in as a client first.", "warning")
        return redirect(url_for("client.view_customization_request", request_id=request_id))
    if int(g.user["id"]) not in (int(record["client_id"]), int(record["freelancer_id"])):
        abort(403)

    conv = get_or_create_conversation(
        client_id=int(record["client_id"]),
        freelancer_id=int(record["freelancer_id"]),
        customization_request_id=request_id,
        subject=f"{record['design_title']} (Request #{request_id})",
    )
    return redirect(url_for("messages.inbox", conversation_id=conv["id"]))


@messages_bp.route("/messages/start/project/<int:project_id>", methods=["GET", "POST"])
@login_required
def start_for_project(project_id: int) -> Any:
    project = get_project_by_id(project_id)
    if project is None:
        abort(404)
    if not user_can_access_project(project, g.user["id"]):
        abort(403)
    if not project.get("freelancer_id"):
        abort(400)

    conv = get_or_create_conversation(
        client_id=int(project["client_id"]),
        freelancer_id=int(project["freelancer_id"]),
        customization_request_id=project.get("customization_request_id"),
        project_id=project_id,
        subject=project["title"],
    )
    return redirect(url_for("messages.inbox", conversation_id=conv["id"]))


@messages_bp.route("/attachments/<int:attachment_id>", methods=["GET"])
@login_required
def download_attachment(attachment_id: int) -> Any:
    att = get_attachment_for_user(attachment_id, g.user["id"])
    if att is None:
        abort(404)
    file_path = resolve_private_attachment_path(att["stored_filename"], subdir="messages")
    if file_path is None:
        abort(404)
    as_attachment = not bool(att["is_image"]) or request.args.get("download") == "1"
    return send_file(
        file_path,
        mimetype=att["mime_type"],
        as_attachment=as_attachment,
        download_name=att["original_filename"],
    )


# ---------------------------------------------------------------------------
# JSON APIs for near-real-time polling & sending
# ---------------------------------------------------------------------------

@messages_bp.route("/api/messages/conversations", methods=["GET"])
@login_required
def api_conversations() -> Any:
    search = (request.args.get("q") or "").strip()
    conversations = list_conversations_for_user(g.user["id"], search=search)
    return jsonify(
        {
            "total_unread": count_total_unread_messages(g.user["id"]),
            "conversations": conversations,
        }
    ), 200


@messages_bp.route("/api/messages/<int:conversation_id>", methods=["GET"])
@login_required
def api_list_messages(conversation_id: int) -> Any:
    conv = get_conversation_by_id(conversation_id)
    if conv is None:
        return jsonify({"error": "not_found", "message": "Conversation not found."}), 404
    if not user_can_access_conversation(conv, g.user["id"]):
        return jsonify({"error": "forbidden", "message": "Not authorized for this conversation."}), 403

    before_raw = request.args.get("before_id")
    after_raw = request.args.get("after_id")
    before_id = int(before_raw) if before_raw and before_raw.isdigit() else None
    after_id = int(after_raw) if after_raw and after_raw.isdigit() else None
    limit_raw = request.args.get("limit")
    limit = int(limit_raw) if limit_raw and limit_raw.isdigit() else 40

    msgs, has_more = list_messages(
        conversation_id,
        limit=limit,
        before_id=before_id,
        after_id=after_id,
    )
    if request.args.get("mark_read", "1") != "0":
        mark_conversation_read(conversation_id, g.user["id"])

    return jsonify(
        {
            "conversation": conv,
            "messages": msgs,
            "has_more": has_more,
            "total_unread": count_total_unread_messages(g.user["id"]),
        }
    ), 200


@messages_bp.route("/api/messages/<int:conversation_id>/send", methods=["POST"])
@login_required
def api_send_message(conversation_id: int) -> Any:
    conv = get_conversation_by_id(conversation_id)
    if conv is None:
        return jsonify({"error": "not_found", "message": "Conversation not found."}), 404
    if not user_can_access_conversation(conv, g.user["id"]):
        return jsonify({"error": "forbidden", "message": "Not authorized for this conversation."}), 403

    is_multipart = bool(request.content_type and "multipart/form-data" in request.content_type.lower())
    if is_multipart:
        csrf_val = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token")
        body_text = request.form.get("body") or ""
        attachment_file = request.files.get("attachment")
    else:
        payload = request.get_json(silent=True)
        if payload is None or not isinstance(payload, dict):
            return jsonify({"error": "invalid_payload", "message": "Expected JSON or multipart form data."}), 400
        csrf_val = request.headers.get("X-CSRF-Token") or payload.get("csrf_token")
        body_text = str(payload.get("body") or "")
        attachment_file = None

    if not validate_csrf_token(csrf_val):
        return jsonify({"error": "csrf_error", "message": "Invalid or missing CSRF token."}), 403

    attachment_meta = None
    if attachment_file is not None and (attachment_file.filename or "").strip():
        attachment_meta, att_error = save_private_attachment(attachment_file, subdir="messages")
        if att_error:
            return jsonify({"error": "validation_error", "message": att_error}), 400

    try:
        message = send_conversation_message(
            conversation_id=conversation_id,
            sender_id=g.user["id"],
            body=body_text,
            attachment_meta=attachment_meta,
        )
    except ValueError as exc:
        return jsonify({"error": "validation_error", "message": str(exc)}), 400

    recipient_id = _other_participant_id(conv, g.user["id"])
    preview = message["body"][:90] if message["body"] else "Sent an attachment"
    create_notification(
        user_id=recipient_id,
        event_type="new_message",
        title=f"New message from {g.user['full_name']}",
        body=preview,
        link_url=url_for("messages.inbox", conversation_id=conversation_id),
    )

    return jsonify({"message": message}), 201


@messages_bp.route("/api/messages/<int:conversation_id>/read", methods=["POST"])
@login_required
def api_mark_read(conversation_id: int) -> Any:
    conv = get_conversation_by_id(conversation_id)
    if conv is None:
        return jsonify({"error": "not_found", "message": "Conversation not found."}), 404
    if not user_can_access_conversation(conv, g.user["id"]):
        return jsonify({"error": "forbidden", "message": "Not authorized for this conversation."}), 403
    csrf_val = request.headers.get("X-CSRF-Token") or (request.get_json(silent=True) or {}).get("csrf_token")
    if not validate_csrf_token(csrf_val):
        return jsonify({"error": "csrf_error", "message": "Invalid or missing CSRF token."}), 403
    marked = mark_conversation_read(conversation_id, g.user["id"])
    return jsonify({"marked": marked, "total_unread": count_total_unread_messages(g.user["id"])}), 200
