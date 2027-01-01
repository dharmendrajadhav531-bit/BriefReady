"""Persistent notifications routes."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, flash, g, jsonify, redirect, render_template, request, url_for

from models.notification import (
    count_unread_notifications,
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
)
from routes.auth import login_required, validate_csrf_token

notifications_bp = Blueprint("notifications", __name__)


@notifications_bp.route("/notifications")
@login_required
def notifications_page() -> Any:
    items = list_notifications(g.user["id"], limit=100)
    unread_count = count_unread_notifications(g.user["id"])
    return render_template(
        "notifications.html",
        notifications=items,
        unread_count=unread_count,
    )


@notifications_bp.route("/notifications/<int:notification_id>/read", methods=["POST"])
@login_required
def mark_read_form(notification_id: int) -> Any:
    if not validate_csrf_token(request.form.get("csrf_token")):
        flash("Session token expired. Please try again.", "error")
        return redirect(url_for("notifications.notifications_page"))
    mark_notification_read(notification_id, g.user["id"])
    return redirect(url_for("notifications.notifications_page"))


@notifications_bp.route("/notifications/read-all", methods=["POST"])
@login_required
def mark_all_read_form() -> Any:
    if not validate_csrf_token(request.form.get("csrf_token")):
        flash("Session token expired. Please try again.", "error")
        return redirect(url_for("notifications.notifications_page"))
    mark_all_notifications_read(g.user["id"])
    flash("All notifications marked as read.", "success")
    return redirect(url_for("notifications.notifications_page"))


@notifications_bp.route("/api/notifications", methods=["GET"])
@login_required
def api_list_notifications() -> Any:
    unread_only = (request.args.get("unread") or "").lower() in {"1", "true", "yes"}
    items = list_notifications(g.user["id"], limit=50, unread_only=unread_only)
    return jsonify(
        {
            "unread_count": count_unread_notifications(g.user["id"]),
            "notifications": items,
        }
    ), 200


@notifications_bp.route("/api/notifications/<int:notification_id>/read", methods=["POST"])
@login_required
def api_mark_read(notification_id: int) -> Any:
    token = request.headers.get("X-CSRF-Token") or (request.get_json(silent=True) or {}).get("csrf_token")
    if not validate_csrf_token(token):
        return jsonify({"error": "csrf_error", "message": "Invalid or missing CSRF token."}), 403
    mark_notification_read(notification_id, g.user["id"])
    return jsonify({"unread_count": count_unread_notifications(g.user["id"])}), 200


@notifications_bp.route("/api/notifications/read-all", methods=["POST"])
@login_required
def api_mark_all_read() -> Any:
    token = request.headers.get("X-CSRF-Token") or (request.get_json(silent=True) or {}).get("csrf_token")
    if not validate_csrf_token(token):
        return jsonify({"error": "csrf_error", "message": "Invalid or missing CSRF token."}), 403
    updated = mark_all_notifications_read(g.user["id"])
    return jsonify({"marked": updated, "unread_count": 0}), 200
