"""BriefReady Flask application factory and entry point."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from flask import Flask, abort, g, jsonify, render_template, request, send_from_directory, session, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

from config import PLACEHOLDER_SECRET_KEYS, get_config
from database.db import check_db_health, init_db, register_db_commands
from models.design import DESIGN_CATEGORIES, count_published_designs, list_published_designs
from models.messaging import count_total_unread_messages
from models.notification import count_unread_notifications
from models.shortlist import list_shortlist_ids
from routes.assistants import assistants_bp
from routes.auth import auth_bp, dashboard_url_for_role, get_csrf_token, load_logged_in_user
from routes.clarify import clarify_bp
from routes.client import client_bp
from routes.freelancer import freelancer_bp
from routes.messages import messages_bp
from routes.notifications import notifications_bp
from routes.projects import projects_bp
from services.ai_service import get_ai_service_status
from services.localization import DEFAULT_CURRENCY, format_currency, format_ist


def create_app(
    config_name: str | None = None,
    config_overrides: dict[str, Any] | None = None,
) -> Flask:
    """Create and configure a BriefReady Flask application instance."""
    app = Flask(__name__)
    app.config.from_object(get_config(config_name))
    if config_overrides:
        app.config.update(config_overrides)

    # Ensure production deployments never boot silently with a missing or placeholder SECRET_KEY.
    if app.config.get("ENV_IS_PRODUCTION") and not app.testing:
        secret = str(app.config.get("SECRET_KEY") or "").strip()
        has_env_secret = bool(app.config.get("HAS_PERSISTENT_SECRET_KEY")) or (
            config_overrides is not None and "SECRET_KEY" in config_overrides
        )
        if not has_env_secret or secret in PLACEHOLDER_SECRET_KEYS or len(secret) < 16:
            raise RuntimeError(
                "Production mode requires a strong persistent SECRET_KEY environment variable "
                "(at least 16 characters, not a placeholder)."
            )

    if not app.config.get("HAS_PERSISTENT_SECRET_KEY") and not app.testing:
        app.logger.warning(
            "SECRET_KEY is not set in environment/.env; using an ephemeral key for this session."
        )

    if app.config.get("TRUST_PROXY_HEADERS"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)  # type: ignore[method-assign]

    register_db_commands(app)
    init_db(app)

    # Register modular blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(clarify_bp)
    app.register_blueprint(client_bp)
    app.register_blueprint(freelancer_bp)
    app.register_blueprint(projects_bp)
    app.register_blueprint(messages_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(assistants_bp)

    @app.before_request
    def _before_request() -> None:
        load_logged_in_user()

    @app.after_request
    def _apply_security_headers(response: Any) -> Any:
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    def _design_image_url(relative_path: str | None) -> str:
        """Resolve demo static assets and uploaded images (even from an external UPLOAD_FOLDER)."""
        if not relative_path:
            return ""
        cleaned = str(relative_path).replace("\\", "/").lstrip("/")
        if cleaned.startswith("uploads/designs/"):
            filename = cleaned.split("/", 2)[-1]
            return url_for("serve_uploaded_design", filename=filename)
        return url_for("static", filename=cleaned)

    @app.route("/uploads/designs/<path:filename>")
    def serve_uploaded_design(filename: str) -> Any:
        """Serve validated uploaded preview images from UPLOAD_FOLDER safely."""
        if "/" in filename or "\\" in filename or ".." in filename:
            abort(404)
        return send_from_directory(app.config["UPLOAD_FOLDER"], filename)

    @app.context_processor
    def _inject_template_context() -> dict[str, Any]:
        user = g.get("user")
        user_id = int(user["id"]) if user is not None else None
        guest_key = session.get("shortlist_guest_key") if user is None else None
        try:
            unread_notif = count_unread_notifications(user_id) if user_id else 0
            unread_msg = count_total_unread_messages(user_id) if user_id else 0
            shortlist_count = len(list_shortlist_ids(user_id, guest_key)) if (user_id or guest_key) else 0
        except Exception:
            unread_notif = 0
            unread_msg = 0
            shortlist_count = 0
        return {
            "app_name": app.config["APP_NAME"],
            "app_stage": app.config["STAGE"],
            "current_year": datetime.now(timezone.utc).year,
            "current_user": user,
            "csrf_token": get_csrf_token,
            "dashboard_url_for_role": dashboard_url_for_role,
            "design_image_url": _design_image_url,
            "format_currency": format_currency,
            "format_ist": format_ist,
            "default_currency": DEFAULT_CURRENCY,
            "unread_notifications_count": unread_notif,
            "unread_messages_count": unread_msg,
            "shortlist_count": shortlist_count,
        }

    @app.route("/")
    def index() -> Any:
        """Render the BriefReady marketing and platform overview landing page."""
        ai_status = get_ai_service_status()
        catalog_count = count_published_designs()
        featured_designs = list_published_designs(sort="newest")[:3]
        return render_template(
            "index.html",
            ai_status=ai_status,
            catalog_count=catalog_count,
            featured_designs=featured_designs,
            categories=DESIGN_CATEGORIES,
        )

    @app.route("/api/health")
    def health_check() -> Any:
        """Lightweight JSON health probe for uptime and Stage 1 verification."""
        db_ok, db_detail = check_db_health()
        ai_status = get_ai_service_status()
        status_code = 200 if db_ok else 503
        return (
            jsonify(
                {
                    "app": app.config["APP_NAME"],
                    "stage": app.config["STAGE"],
                    "status": "ok" if db_ok else "degraded",
                    "database": {"healthy": db_ok, "detail": db_detail},
                    "ai_service": ai_status,
                }
            ),
            status_code,
        )

    @app.route("/api/ai/status")
    def ai_status_endpoint() -> Any:
        """Expose honest configuration status of the modular AI service."""
        return jsonify(get_ai_service_status()), 200

    def _render_error(status_code: int, title: str, message: str) -> Any:
        if request.path.startswith("/api/"):
            return jsonify({"error": title, "message": message, "status": status_code}), status_code
        return (
            render_template(
                "error.html",
                status_code=status_code,
                title=title,
                message=message,
            ),
            status_code,
        )

    @app.errorhandler(403)
    def handle_403(_error: Any) -> Any:
        return _render_error(
            403,
            "Access restricted",
            "Your account role does not have permission to open this workspace.",
        )

    @app.errorhandler(404)
    def handle_404(_error: Any) -> Any:
        return _render_error(
            404,
            "Page not found",
            "We could not find the page you requested. Use the navigation bar to head back.",
        )

    @app.errorhandler(413)
    def handle_413(_error: Any) -> Any:
        return _render_error(
            413,
            "File too large",
            "Uploaded preview images must be 5 MB or smaller. Please compress the image and try again.",
        )

    @app.errorhandler(500)
    def handle_500(error: Any) -> Any:
        logging.getLogger(__name__).exception("Unhandled server error: %s", error)
        return _render_error(
            500,
            "Something went wrong",
            "An unexpected server error occurred. Please try again in a moment.",
        )

    return app


app = create_app()


if __name__ == "__main__":
    app.run(
        host=app.config["HOST"],
        port=app.config["PORT"],
        debug=app.config["DEBUG"],
    )
