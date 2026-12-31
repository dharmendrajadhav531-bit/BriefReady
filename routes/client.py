"""Client dashboard, design discovery, details, and customization routes."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlparse

from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, session, url_for

from models.customization import (
    create_customization_request,
    get_customization_request_by_id,
    list_customization_requests_for_client,
    list_customization_requests_for_freelancer,
)
from models.design import (
    DESIGN_CATEGORIES,
    count_published_designs,
    get_published_design_by_id,
    list_published_designs,
)
from models.project import get_client_metrics
from models.quotation import (
    get_quotation_by_id,
    list_quotations_for_client,
    list_quotations_for_request,
    respond_to_quotation,
)
from routes.auth import login_required, role_required, validate_csrf_token
from services.ai_service import (
    AIServiceError,
    analyze_customization_request,
    build_combined_customization_text,
    get_ai_service_status,
)

client_bp = Blueprint("client", __name__)
logger = logging.getLogger(__name__)

MAX_FIELD_LENGTH = 1500
MAX_BRIEF_LENGTH = 12000

CUSTOMIZATION_FIELDS = (
    "color_changes",
    "font_preferences",
    "layout_changes",
    "pages_changes",
    "features_to_add",
    "content_changes",
    "reference_url",
    "additional_instructions",
)


def _extract_and_validate_customization(payload: dict[str, Any]) -> tuple[dict[str, str], str | None]:
    """Validate incoming customization fields without ever reading client prices."""
    fields: dict[str, str] = {}
    for field in CUSTOMIZATION_FIELDS:
        raw_value = payload.get(field, "")
        if raw_value is None:
            raw_value = ""
        if not isinstance(raw_value, str):
            return {}, f"Field '{field}' must be text."
        cleaned = raw_value.strip()
        if len(cleaned) > MAX_FIELD_LENGTH:
            return {}, f"Field '{field.replace('_', ' ')}' must be {MAX_FIELD_LENGTH} characters or fewer."
        fields[field] = cleaned

    ref_url = fields["reference_url"]
    if ref_url:
        parsed = urlparse(ref_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return {}, "Reference website URL must start with http:// or https:// and include a valid domain."

    if not any(fields.values()):
        return {}, "Please describe at least one customization change before continuing."

    return fields, None


@client_bp.route("/client/dashboard")
@role_required("client")
def dashboard() -> Any:
    """Client workspace entry point backed by live SQLite counts, requests, and quotes."""
    metrics = get_client_metrics(g.user["id"])
    catalog_count = count_published_designs()
    ai_status = get_ai_service_status()
    saved_customizations = list_customization_requests_for_client(g.user["id"])
    received_quotations = list_quotations_for_client(g.user["id"])
    return render_template(
        "client_dashboard.html",
        metrics=metrics,
        catalog_count=catalog_count,
        ai_status=ai_status,
        saved_customizations=saved_customizations,
        received_quotations=received_quotations,
    )


@client_bp.route("/client/quotations")
@role_required("client")
def client_quotations() -> Any:
    """Client quotation comparison view with accept/decline controls."""
    quotations = list_quotations_for_client(g.user["id"])
    latest_quotes = [q for q in quotations if q["is_latest"]]
    history_quotes = [q for q in quotations if not q["is_latest"]]
    return render_template(
        "client_quotations.html",
        latest_quotes=latest_quotes,
        history_quotes=history_quotes,
        all_quotations=quotations,
    )


@client_bp.route("/client/quotations/<int:quotation_id>/respond", methods=["POST"])
@role_required("client")
def respond_quotation_route(quotation_id: int) -> Any:
    """Accept or decline a freelancer quotation strictly for the owning client."""
    if not validate_csrf_token(request.form.get("csrf_token")):
        flash("Your form session expired. Please try again.", "error")
        return redirect(url_for("client.client_quotations"))

    decision = (request.form.get("decision") or "").strip().lower()
    response_note = (request.form.get("response_note") or "").strip()
    if len(response_note) > 1000:
        flash("Response note must be 1,000 characters or fewer.", "error")
        return redirect(url_for("client.client_quotations"))

    try:
        updated = respond_to_quotation(
            quotation_id=quotation_id,
            client_id=g.user["id"],
            decision=decision,
            response_note=response_note,
        )
        flash(
            f"Quotation v{updated['version_number']} has been {updated['status']}.",
            "success",
        )
    except LookupError:
        abort(404)
    except PermissionError:
        abort(403)
    except ValueError as exc:
        flash(str(exc), "error")

    next_target = (request.form.get("next") or "").strip()
    if next_target == "request":
        quote = get_quotation_by_id(quotation_id)
        if quote:
            return redirect(url_for("client.view_customization_request", request_id=quote["customization_request_id"]))
    return redirect(url_for("client.client_quotations"))


@client_bp.route("/explore")
def explore_designs() -> Any:
    """Public design discovery page wired to SQLite query filters."""
    search = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "").strip()
    sort = (request.args.get("sort") or "newest").strip()
    raw_max_price = (request.args.get("max_price") or "").strip()

    max_price: float | None = None
    filter_error: str | None = None
    if raw_max_price:
        try:
            parsed = float(raw_max_price)
            if parsed < 0:
                filter_error = "Maximum budget cannot be negative."
            else:
                max_price = parsed
        except ValueError:
            filter_error = "Please enter a valid number for maximum budget."

    designs = list_published_designs(
        search=search,
        category=category,
        max_price=max_price,
        sort=sort,
    )
    total_catalog = count_published_designs()
    has_demo_designs = any(item["is_demo"] for item in designs)

    return render_template(
        "explore_designs.html",
        designs=designs,
        categories=DESIGN_CATEGORIES,
        total_catalog=total_catalog,
        has_demo_designs=has_demo_designs,
        filters={
            "q": search,
            "category": category,
            "max_price": raw_max_price,
            "sort": sort,
        },
        filter_error=filter_error,
    )


@client_bp.route("/designs/<int:design_id>")
def design_detail(design_id: int) -> Any:
    """Render full design preview, included pages, technologies, and freelancer info."""
    design = get_published_design_by_id(design_id)
    if design is None:
        abort(404)
    return render_template("design_detail.html", design=design)


@client_bp.route("/designs/<int:design_id>/customize")
def customize_design(design_id: int) -> Any:
    """Render the customization request form and AI analyzer for a chosen design."""
    design = get_published_design_by_id(design_id)
    if design is None:
        abort(404)
    ai_status = get_ai_service_status()
    return render_template(
        "customize_design.html",
        design=design,
        ai_status=ai_status,
        max_field_length=MAX_FIELD_LENGTH,
    )


@client_bp.route("/customization-requests/<int:request_id>")
def view_customization_request(request_id: int) -> Any:
    """Display a saved customization request persisted in SQLite."""
    record = get_customization_request_by_id(request_id)
    if record is None:
        abort(404)

    # If the request belongs to a client account, restrict to that client and assigned freelancer.
    # For guest submissions (client_id IS NULL), restrict to the submitting session and assigned freelancer.
    owner_client_id = record.get("client_id")
    if owner_client_id is not None:
        if g.user is None:
            abort(403)
        if int(g.user["id"]) not in (int(owner_client_id), int(record["freelancer_id"])):
            abort(403)
    else:
        is_assigned_freelancer = g.user is not None and int(g.user["id"]) == int(record["freelancer_id"])
        guest_ids = session.get("guest_request_ids") or []
        if not is_assigned_freelancer and int(request_id) not in guest_ids:
            abort(403)

    quotations = list_quotations_for_request(request_id)
    can_respond = (
        g.user is not None
        and g.user["role"] == "client"
        and owner_client_id is not None
        and int(g.user["id"]) == int(owner_client_id)
    )
    return render_template(
        "customization_saved.html",
        record=record,
        quotations=quotations,
        can_respond=can_respond,
    )


# ---------------------------------------------------------------------------
# JSON API endpoints
# ---------------------------------------------------------------------------

@client_bp.route("/api/designs", methods=["GET"])
def api_list_designs() -> Any:
    """Return filtered published designs as JSON."""
    search = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "").strip()
    sort = (request.args.get("sort") or "newest").strip()
    raw_max_price = (request.args.get("max_price") or "").strip()

    max_price: float | None = None
    if raw_max_price:
        try:
            parsed = float(raw_max_price)
            if parsed < 0:
                return jsonify({"error": "validation_error", "message": "max_price cannot be negative."}), 400
            max_price = parsed
        except ValueError:
            return jsonify({"error": "validation_error", "message": "max_price must be a valid number."}), 400

    designs = list_published_designs(
        search=search,
        category=category,
        max_price=max_price,
        sort=sort,
    )
    return jsonify({"count": len(designs), "designs": designs}), 200


@client_bp.route("/api/designs/<int:design_id>", methods=["GET"])
def api_get_design(design_id: int) -> Any:
    """Return full details for a single published design."""
    design = get_published_design_by_id(design_id)
    if design is None:
        return jsonify({"error": "not_found", "message": "Design not found."}), 404
    return jsonify(design), 200


@client_bp.route("/api/designs/<int:design_id>/analyze-customization", methods=["POST"])
def api_analyze_customization(design_id: int) -> Any:
    """Run local rule-based AI clarification on a design customization form."""
    design = get_published_design_by_id(design_id)
    if design is None:
        return jsonify({"error": "not_found", "message": "Selected design was not found."}), 404

    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return jsonify({"error": "invalid_payload", "message": "Expected a JSON object body."}), 400

    fields, error = _extract_and_validate_customization(payload)
    if error:
        return jsonify({"error": "validation_error", "message": error}), 400

    try:
        analysis = analyze_customization_request(design_context=design, customization=fields)
    except ValueError as exc:
        return jsonify({"error": "validation_error", "message": str(exc)}), 400
    except AIServiceError as exc:
        logger.warning("Customization analysis failed: %s", exc)
        return jsonify({"error": "ai_service_error", "message": str(exc)}), 503
    except Exception:
        logger.exception("Unexpected error during customization analysis.")
        return jsonify({"error": "internal_error", "message": "Unable to analyze customization right now."}), 500

    return jsonify(analysis), 200


@client_bp.route("/api/designs/<int:design_id>/customize", methods=["POST"])
def api_save_customization(design_id: int) -> Any:
    """Persist a customization request in SQLite with authoritative freelancer pricing."""
    design = get_published_design_by_id(design_id)
    if design is None:
        return jsonify({"error": "not_found", "message": "Selected design was not found."}), 404

    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return jsonify({"error": "invalid_payload", "message": "Expected a JSON object body."}), 400

    # Enforce session-bound CSRF token for cookie-authenticated customization saves.
    if g.user is not None:
        submitted_csrf = request.headers.get("X-CSRF-Token") or payload.get("csrf_token")
        if not validate_csrf_token(submitted_csrf):
            return jsonify({"error": "csrf_error", "message": "Invalid or missing CSRF token."}), 403

    fields, error = _extract_and_validate_customization(payload)
    if error:
        return jsonify({"error": "validation_error", "message": error}), 400

    edited_brief = payload.get("structured_brief")
    if edited_brief is not None:
        if not isinstance(edited_brief, str):
            return jsonify({"error": "validation_error", "message": "structured_brief must be text."}), 400
        if len(edited_brief) > MAX_BRIEF_LENGTH:
            return jsonify(
                {
                    "error": "validation_error",
                    "message": f"structured_brief must be {MAX_BRIEF_LENGTH} characters or fewer.",
                }
            ), 400
        edited_brief = edited_brief.strip()

    # Run deterministic analysis server-side so stored analysis always matches the saved request.
    analysis = analyze_customization_request(design_context=design, customization=fields)
    combined_request = build_combined_customization_text(fields)
    final_brief = edited_brief if edited_brief else analysis["sections"]["structured_project_brief"]

    client_id = g.user["id"] if g.user is not None and g.user["role"] == "client" else None

    # SECURITY: Freelancer base price is ALWAYS read from `design` in SQLite; client price fields are ignored.
    saved = create_customization_request(
        design=design,
        fields=fields,
        combined_request=combined_request,
        analysis=analysis,
        structured_brief=final_brief,
        client_id=client_id,
    )

    if client_id is None:
        guest_ids = [int(i) for i in (session.get("guest_request_ids") or [])]
        if int(saved["id"]) not in guest_ids:
            guest_ids.append(int(saved["id"]))
        session["guest_request_ids"] = guest_ids[-50:]
        session.modified = True

    return (
        jsonify(
            {
                "id": saved["id"],
                "design_id": saved["design_id"],
                "status": saved["status"],
                "design_base_price_snapshot": saved["design_base_price_snapshot"],
                "currency": saved["currency"],
                "created_at": saved["created_at"],
                "message": "Customization request saved successfully to SQLite.",
                "view_url": url_for("client.view_customization_request", request_id=saved["id"]),
            }
        ),
        201,
    )


@client_bp.route("/api/customization-requests", methods=["GET"])
@login_required
def api_list_customization_requests() -> Any:
    """List saved customization requests for the authenticated user."""
    if g.user["role"] == "freelancer":
        rows = list_customization_requests_for_freelancer(g.user["id"])
    else:
        rows = list_customization_requests_for_client(g.user["id"])
    return jsonify({"count": len(rows), "requests": rows}), 200


@client_bp.route("/api/quotations/<int:quotation_id>", methods=["GET"])
@login_required
def api_get_quotation(quotation_id: int) -> Any:
    """Return a single quotation only to its owning client or freelancer."""
    quote = get_quotation_by_id(quotation_id)
    if quote is None:
        return jsonify({"error": "not_found", "message": "Quotation not found."}), 404
    is_owner_client = quote.get("client_id") is not None and int(quote["client_id"]) == int(g.user["id"])
    is_owner_freelancer = int(quote["freelancer_id"]) == int(g.user["id"])
    if not (is_owner_client or is_owner_freelancer):
        return jsonify({"error": "forbidden", "message": "Not authorized to view this quotation."}), 403
    return jsonify(quote), 200


@client_bp.route("/api/client/quotations/<int:quotation_id>/respond", methods=["POST"])
@role_required("client")
def api_respond_quotation(quotation_id: int) -> Any:
    """Accept or decline a quotation via JSON API strictly for the owning client."""
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return jsonify({"error": "invalid_payload", "message": "Expected a JSON object body."}), 400

    submitted_csrf = request.headers.get("X-CSRF-Token") or payload.get("csrf_token")
    if not validate_csrf_token(submitted_csrf):
        return jsonify({"error": "csrf_error", "message": "Invalid or missing CSRF token."}), 403

    decision = str(payload.get("decision") or "").strip().lower()
    note = str(payload.get("response_note") or "").strip()
    if len(note) > 1000:
        return jsonify({"error": "validation_error", "message": "response_note must be 1000 characters or fewer."}), 400

    try:
        updated = respond_to_quotation(
            quotation_id=quotation_id,
            client_id=g.user["id"],
            decision=decision,
            response_note=note,
        )
    except LookupError:
        return jsonify({"error": "not_found", "message": "Quotation not found."}), 404
    except PermissionError:
        return jsonify({"error": "forbidden", "message": "Not authorized to respond to this quotation."}), 403
    except ValueError as exc:
        return jsonify({"error": "validation_error", "message": str(exc)}), 400

    return jsonify(updated), 200
