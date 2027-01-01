"""Freelancer workspace, profile, design listings, requests & quotation routes."""

from __future__ import annotations

import math
from typing import Any
from urllib.parse import urlparse

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from models.analytics import get_freelancer_analytics
from models.customization import (
    ALLOWED_REQUEST_STATUSES,
    REQUEST_STATUS_LABELS,
    get_customization_request_by_id,
    list_customization_requests_for_freelancer,
    update_customization_status,
)
from models.design import (
    DESIGN_CATEGORIES,
    create_design,
    delete_design,
    get_design_by_id_for_owner,
    list_designs_for_freelancer,
    parse_line_or_comma_list,
    set_design_published,
    update_design,
)
from models.notification import count_unread_notifications, create_notification, list_notifications
from models.project import get_freelancer_metrics, get_project_for_request, list_projects_for_user
from models.quotation import (
    create_quotation,
    list_quotations_for_freelancer,
    list_quotations_for_request,
)
from models.requirement import (
    get_scope_diff_for_request,
    list_requirement_history,
    list_requirements,
    seed_requirements_from_analysis,
)
from models.user import (
    VALID_AVAILABILITY,
    compute_profile_completion,
    get_freelancer_profile,
    update_freelancer_profile,
)
from routes.auth import role_required, validate_csrf_token
from services.ai_service import get_ai_service_status
from services.uploads import delete_design_image_file, save_design_image

freelancer_bp = Blueprint("freelancer", __name__)

SUPPORTED_CURRENCIES = ("INR", "USD", "EUR", "GBP")
MAX_TITLE_LENGTH = 120
MAX_SUMMARY_LENGTH = 260
MAX_DESCRIPTION_LENGTH = 4000
MAX_SCOPE_LENGTH = 4000
MAX_PRICE = 100_000_000.0


def _validate_http_url(url: str) -> bool:
    if not url:
        return True
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _validate_design_form(form: Any) -> tuple[dict[str, Any], list[str]]:
    title = (form.get("title") or "").strip()
    category = (form.get("category") or "").strip()
    summary = (form.get("summary") or "").strip()
    description = (form.get("description") or "").strip()
    included_pages_raw = (form.get("included_pages") or "").strip()
    features_raw = (form.get("features") or "").strip()
    technologies_raw = (form.get("technologies") or "").strip()
    demo_url = (form.get("demo_url") or "").strip()
    price_raw = (form.get("base_price") or "").strip()
    currency = (form.get("currency") or "INR").strip().upper()
    delivery_raw = (form.get("delivery_days") or "14").strip()
    is_published = (form.get("is_published") or "").strip().lower() in {"1", "true", "on", "yes"}

    errors: list[str] = []

    if len(title) < 3:
        errors.append("Design title must be at least 3 characters.")
    elif len(title) > MAX_TITLE_LENGTH:
        errors.append(f"Design title must be {MAX_TITLE_LENGTH} characters or fewer.")

    if category not in DESIGN_CATEGORIES:
        errors.append("Please select a valid design category.")

    if len(summary) > MAX_SUMMARY_LENGTH:
        errors.append(f"Short summary must be {MAX_SUMMARY_LENGTH} characters or fewer.")

    if len(description) < 10:
        errors.append("Please provide a description of at least 10 characters.")
    elif len(description) > MAX_DESCRIPTION_LENGTH:
        errors.append(f"Description must be {MAX_DESCRIPTION_LENGTH} characters or fewer.")

    if not _validate_http_url(demo_url):
        errors.append("External demo URL must start with http:// or https:// and include a valid domain.")
    elif len(demo_url) > 500:
        errors.append("External demo URL must be 500 characters or fewer.")

    if not summary and description:
        summary = description[:160].strip()

    base_price = 0.0
    if not price_raw:
        errors.append("Please enter your design price.")
    else:
        try:
            base_price = float(price_raw)
            if not math.isfinite(base_price) or base_price < 0 or base_price > MAX_PRICE:
                errors.append("Design price must be a finite number between 0 and 100,000,000.")
        except ValueError:
            errors.append("Design price must be a valid number.")

    if currency not in SUPPORTED_CURRENCIES:
        errors.append("Please select a supported currency.")

    delivery_days = 14
    try:
        delivery_days = int(delivery_raw)
        if not 1 <= delivery_days <= 365:
            errors.append("Estimated delivery time must be between 1 and 365 days.")
    except ValueError:
        errors.append("Estimated delivery time must be a whole number of days.")

    included_pages = parse_line_or_comma_list(included_pages_raw)
    features = parse_line_or_comma_list(features_raw)
    technologies = parse_line_or_comma_list(technologies_raw)

    cleaned = {
        "title": title,
        "category": category,
        "summary": summary,
        "description": description,
        "included_pages": included_pages,
        "features": features,
        "technologies": technologies,
        "included_pages_raw": included_pages_raw,
        "features_raw": features_raw,
        "technologies_raw": technologies_raw,
        "demo_url": demo_url,
        "base_price": base_price,
        "base_price_raw": price_raw,
        "currency": currency,
        "delivery_days": delivery_days,
        "delivery_days_raw": delivery_raw,
        "is_published": is_published,
    }
    return cleaned, errors


def _validate_quotation_input(data: Any) -> tuple[dict[str, Any], list[str]]:
    price_raw = str(data.get("price") or "").strip()
    currency = str(data.get("currency") or "INR").strip().upper()
    delivery_raw = str(data.get("delivery_days") or "").strip()
    work_scope = str(data.get("work_scope") or "").strip()
    included_deliverables = str(data.get("included_deliverables") or "").strip()
    exclusions = str(data.get("exclusions") or "").strip()
    additional_notes = str(data.get("additional_notes") or "").strip()

    errors: list[str] = []
    price = 0.0
    if not price_raw:
        errors.append("Please enter a quoted project price.")
    else:
        try:
            price = float(price_raw)
            if not math.isfinite(price) or price < 0 or price > MAX_PRICE:
                errors.append("Quoted price must be a finite number between 0 and 100,000,000.")
        except ValueError:
            errors.append("Quoted price must be a valid number.")

    if currency not in SUPPORTED_CURRENCIES:
        errors.append("Please choose a supported currency.")

    delivery_days = 0
    if not delivery_raw:
        errors.append("Please enter an estimated delivery time in days.")
    else:
        try:
            delivery_days = int(delivery_raw)
            if not 1 <= delivery_days <= 365:
                errors.append("Estimated delivery time must be between 1 and 365 days.")
        except ValueError:
            errors.append("Estimated delivery time must be a whole number of days.")

    if len(work_scope) < 10:
        errors.append("Please describe the work scope (at least 10 characters).")
    elif len(work_scope) > MAX_SCOPE_LENGTH:
        errors.append(f"Work scope must be {MAX_SCOPE_LENGTH} characters or fewer.")

    for label, val in (
        ("Included deliverables", included_deliverables),
        ("Exclusions", exclusions),
        ("Additional notes", additional_notes),
    ):
        if len(val) > MAX_SCOPE_LENGTH:
            errors.append(f"{label} must be {MAX_SCOPE_LENGTH} characters or fewer.")

    return {
        "price": price,
        "price_raw": price_raw,
        "currency": currency,
        "delivery_days": delivery_days,
        "delivery_days_raw": delivery_raw,
        "work_scope": work_scope,
        "included_deliverables": included_deliverables,
        "exclusions": exclusions,
        "additional_notes": additional_notes,
    }, errors


@freelancer_bp.route("/freelancer/dashboard")
@role_required("freelancer")
def dashboard() -> Any:
    """Freelancer workspace overview backed by live SQLite stats and analytics."""
    profile = get_freelancer_profile(g.user["id"])
    metrics = get_freelancer_metrics(g.user["id"])
    chart_data = get_freelancer_analytics(g.user["id"], range_key="all", granularity="month")
    completion = compute_profile_completion(profile)
    ai_status = get_ai_service_status()
    recent_designs = list_designs_for_freelancer(g.user["id"])[:4]
    recent_requests = list_customization_requests_for_freelancer(g.user["id"])[:5]
    projects = list_projects_for_user(g.user["id"], "freelancer")
    recent_notifications = list_notifications(g.user["id"], limit=5)
    unread_notif_count = count_unread_notifications(g.user["id"])
    return render_template(
        "freelancer_dashboard.html",
        profile=profile,
        completion=completion,
        metrics=metrics,
        chart_data=chart_data,
        ai_status=ai_status,
        recent_designs=recent_designs,
        recent_requests=recent_requests,
        projects=projects,
        recent_notifications=recent_notifications,
        unread_notif_count=unread_notif_count,
    )


@freelancer_bp.route("/freelancer/profile", methods=["GET", "POST"])
@role_required("freelancer")
def edit_profile() -> Any:
    """Create or edit the logged-in freelancer's own profile."""
    profile = get_freelancer_profile(g.user["id"]) or {}
    errors: list[str] = []

    if request.method == "POST":
        if not validate_csrf_token(request.form.get("csrf_token")):
            flash("Your form session expired. Please try again.", "error")
            return redirect(url_for("freelancer.edit_profile"))

        headline = (request.form.get("headline") or "").strip()
        bio = (request.form.get("bio") or "").strip()
        skills = (request.form.get("skills") or "").strip()
        technologies = (request.form.get("technologies") or "").strip()
        experience = (request.form.get("experience") or "").strip()
        portfolio_url = (request.form.get("portfolio_url") or "").strip()
        portfolio_summary = (request.form.get("portfolio_summary") or "").strip()
        starting_price_raw = (request.form.get("starting_price") or "").strip()
        currency = (request.form.get("currency") or "INR").strip().upper()
        availability = (request.form.get("availability") or "open").strip().lower()

        if len(headline) > 150:
            errors.append("Headline must be 150 characters or fewer.")
        if len(bio) > 3000:
            errors.append("Biography must be 3,000 characters or fewer.")
        if len(skills) > 1000 or len(technologies) > 1000:
            errors.append("Skills and technologies must each be 1,000 characters or fewer.")
        if len(experience) > 1000:
            errors.append("Experience summary must be 1,000 characters or fewer.")
        if len(portfolio_summary) > 2000:
            errors.append("Portfolio summary must be 2,000 characters or fewer.")
        if not _validate_http_url(portfolio_url):
            errors.append("Portfolio URL must start with http:// or https:// and include a valid domain.")

        starting_price: float | None = None
        if starting_price_raw:
            try:
                parsed = float(starting_price_raw)
                if parsed < 0 or parsed > MAX_PRICE:
                    errors.append("Starting price must be between 0 and 100,000,000.")
                else:
                    starting_price = parsed
            except ValueError:
                errors.append("Starting price must be a valid number.")

        if currency not in SUPPORTED_CURRENCIES:
            errors.append("Please select a supported currency.")
        if availability not in VALID_AVAILABILITY:
            errors.append("Please select a valid availability status.")

        if not errors:
            update_freelancer_profile(
                user_id=g.user["id"],
                headline=headline,
                bio=bio,
                skills=skills,
                technologies=technologies,
                experience=experience,
                portfolio_url=portfolio_url,
                portfolio_summary=portfolio_summary,
                starting_price=starting_price,
                currency=currency,
                availability=availability,
            )
            flash("Your freelancer profile has been updated.", "success")
            return redirect(url_for("freelancer.edit_profile"))

        profile = {
            **profile,
            "headline": headline,
            "bio": bio,
            "skills": skills,
            "technologies": technologies,
            "experience": experience,
            "portfolio_url": portfolio_url,
            "portfolio_summary": portfolio_summary,
            "starting_price": starting_price_raw,
            "currency": currency,
            "availability": availability,
        }

    completion = compute_profile_completion(profile)
    status_code = 400 if errors else 200
    return (
        render_template(
            "freelancer_profile.html",
            profile=profile,
            completion=completion,
            currencies=SUPPORTED_CURRENCIES,
            availabilities=VALID_AVAILABILITY,
            errors=errors,
        ),
        status_code,
    )


# ---------------------------------------------------------------------------
# Design Upload & Listing Management (Owner-only)
# ---------------------------------------------------------------------------

@freelancer_bp.route("/freelancer/designs")
@role_required("freelancer")
def manage_designs() -> Any:
    """List all published and draft designs belonging to the logged-in freelancer."""
    designs = list_designs_for_freelancer(g.user["id"])
    return render_template("freelancer_designs.html", designs=designs)


@freelancer_bp.route("/freelancer/designs/new", methods=["GET", "POST"])
@role_required("freelancer")
def new_design() -> Any:
    """Upload and optionally publish a new website design listing."""
    form_data: dict[str, Any] = {
        "title": "",
        "category": DESIGN_CATEGORIES[0],
        "summary": "",
        "description": "",
        "included_pages_raw": "",
        "features_raw": "",
        "technologies_raw": "",
        "demo_url": "",
        "base_price_raw": "",
        "currency": "INR",
        "delivery_days_raw": "14",
        "is_published": True,
    }
    errors: list[str] = []

    if request.method == "POST":
        if not validate_csrf_token(request.form.get("csrf_token")):
            flash("Your form session expired. Please try again.", "error")
            return redirect(url_for("freelancer.new_design"))

        form_data, errors = _validate_design_form(request.form)

        image_file = request.files.get("preview_image")
        saved_image_path: str | None = None
        if not image_file or not (image_file.filename or "").strip():
            errors.append("Please upload a website preview image (PNG, JPEG, GIF, or WebP).")
        else:
            saved_image_path, img_error = save_design_image(image_file)
            if img_error:
                errors.append(img_error)

        if errors:
            if saved_image_path:
                delete_design_image_file(saved_image_path)
            return render_template(
                "freelancer_design_form.html",
                mode="create",
                design=None,
                form_data=form_data,
                categories=DESIGN_CATEGORIES,
                currencies=SUPPORTED_CURRENCIES,
                errors=errors,
            ), 400

        created = create_design(
            freelancer_id=g.user["id"],
            title=form_data["title"],
            category=form_data["category"],
            summary=form_data["summary"],
            description=form_data["description"],
            included_pages=form_data["included_pages"],
            features=form_data["features"],
            technologies=form_data["technologies"],
            preview_image=saved_image_path or "",
            demo_url=form_data["demo_url"],
            base_price=form_data["base_price"],
            currency=form_data["currency"],
            delivery_days=form_data["delivery_days"],
            is_published=form_data["is_published"],
        )
        status_word = "published" if created["is_published"] else "saved as draft"
        flash(f'Design "{created["title"]}" {status_word} successfully.', "success")
        return redirect(url_for("freelancer.manage_designs"))

    return render_template(
        "freelancer_design_form.html",
        mode="create",
        design=None,
        form_data=form_data,
        categories=DESIGN_CATEGORIES,
        currencies=SUPPORTED_CURRENCIES,
        errors=errors,
    )


@freelancer_bp.route("/freelancer/designs/<int:design_id>/edit", methods=["GET", "POST"])
@role_required("freelancer")
def edit_design(design_id: int) -> Any:
    """Edit an existing design owned strictly by the logged-in freelancer."""
    design = get_design_by_id_for_owner(design_id)
    if design is None:
        abort(404)
    if int(design["freelancer_id"]) != int(g.user["id"]):
        abort(403)

    form_data: dict[str, Any] = {
        "title": design["title"],
        "category": design["category"],
        "summary": design["summary"],
        "description": design["description"],
        "included_pages_raw": "\n".join(design["included_pages"]),
        "features_raw": "\n".join(design["features"]),
        "technologies_raw": ", ".join(design["technologies"]),
        "demo_url": design.get("demo_url") or "",
        "base_price_raw": f"{float(design['base_price']):.2f}",
        "currency": design["currency"],
        "delivery_days_raw": str(design["delivery_days"]),
        "is_published": bool(design["is_published"]),
    }
    errors: list[str] = []

    if request.method == "POST":
        if not validate_csrf_token(request.form.get("csrf_token")):
            flash("Your form session expired. Please try again.", "error")
            return redirect(url_for("freelancer.edit_design", design_id=design_id))

        form_data, errors = _validate_design_form(request.form)

        image_file = request.files.get("preview_image")
        new_image_path: str | None = None
        if image_file and (image_file.filename or "").strip():
            new_image_path, img_error = save_design_image(image_file)
            if img_error:
                errors.append(img_error)

        if errors:
            if new_image_path:
                delete_design_image_file(new_image_path)
            return render_template(
                "freelancer_design_form.html",
                mode="edit",
                design=design,
                form_data=form_data,
                categories=DESIGN_CATEGORIES,
                currencies=SUPPORTED_CURRENCIES,
                errors=errors,
            ), 400

        old_image_path = design["preview_image"]
        update_design(
            design_id=design_id,
            freelancer_id=g.user["id"],
            title=form_data["title"],
            category=form_data["category"],
            summary=form_data["summary"],
            description=form_data["description"],
            included_pages=form_data["included_pages"],
            features=form_data["features"],
            technologies=form_data["technologies"],
            base_price=form_data["base_price"],
            currency=form_data["currency"],
            delivery_days=form_data["delivery_days"],
            is_published=form_data["is_published"],
            preview_image=new_image_path,
            demo_url=form_data["demo_url"],
        )
        if new_image_path and old_image_path and old_image_path != new_image_path:
            delete_design_image_file(old_image_path)

        flash(f'Design "{form_data["title"]}" updated successfully.', "success")
        return redirect(url_for("freelancer.manage_designs"))

    return render_template(
        "freelancer_design_form.html",
        mode="edit",
        design=design,
        form_data=form_data,
        categories=DESIGN_CATEGORIES,
        currencies=SUPPORTED_CURRENCIES,
        errors=errors,
    )


@freelancer_bp.route("/freelancer/designs/<int:design_id>/toggle-publish", methods=["POST"])
@role_required("freelancer")
def toggle_publish_design(design_id: int) -> Any:
    """Publish or unpublish an owned design listing."""
    if not validate_csrf_token(request.form.get("csrf_token")):
        flash("Your form session expired. Please try again.", "error")
        return redirect(url_for("freelancer.manage_designs"))

    design = get_design_by_id_for_owner(design_id)
    if design is None:
        abort(404)
    if int(design["freelancer_id"]) != int(g.user["id"]):
        abort(403)

    target_state = not bool(design["is_published"])
    set_design_published(design_id, g.user["id"], target_state)
    state_label = "published to the catalog" if target_state else "unpublished (saved as draft)"
    flash(f'"{design["title"]}" is now {state_label}.', "success")
    return redirect(url_for("freelancer.manage_designs"))


@freelancer_bp.route("/freelancer/designs/<int:design_id>/delete", methods=["POST"])
@role_required("freelancer")
def delete_design_route(design_id: int) -> Any:
    """Delete an owned design listing and remove its uploaded preview file."""
    if not validate_csrf_token(request.form.get("csrf_token")):
        flash("Your form session expired. Please try again.", "error")
        return redirect(url_for("freelancer.manage_designs"))

    design = get_design_by_id_for_owner(design_id)
    if design is None:
        abort(404)
    if int(design["freelancer_id"]) != int(g.user["id"]):
        abort(403)

    preview_path = design["preview_image"]
    deleted = delete_design(design_id, g.user["id"])
    if deleted:
        delete_design_image_file(preview_path)
        flash(f'Design "{design["title"]}" was deleted.', "info")
    return redirect(url_for("freelancer.manage_designs"))


# ---------------------------------------------------------------------------
# Incoming Customization Requests & Quotations (Assigned freelancer only)
# ---------------------------------------------------------------------------

@freelancer_bp.route("/freelancer/requests")
@role_required("freelancer")
def incoming_requests() -> Any:
    """Display customization requests targeting this freelancer's designs."""
    status_filter = (request.args.get("status") or "").strip().lower()
    if status_filter not in ALLOWED_REQUEST_STATUSES:
        status_filter = ""
    requests_list = list_customization_requests_for_freelancer(
        g.user["id"],
        status_filter=status_filter,
    )
    return render_template(
        "freelancer_requests.html",
        requests_list=requests_list,
        status_filter=status_filter,
        allowed_statuses=ALLOWED_REQUEST_STATUSES,
        status_labels=REQUEST_STATUS_LABELS,
    )


@freelancer_bp.route("/freelancer/requests/<int:request_id>")
@role_required("freelancer")
def review_request(request_id: int) -> Any:
    """Review an incoming customization request, AI brief, status, and quote history."""
    record = get_customization_request_by_id(request_id)
    if record is None:
        abort(404)
    if int(record["freelancer_id"]) != int(g.user["id"]):
        abort(403)

    quotations = list_quotations_for_request(request_id)
    latest_quote = quotations[0] if quotations else None
    requirements = seed_requirements_from_analysis(request_id, record.get("analysis"), g.user["id"])
    req_history = list_requirement_history(request_id)
    scope_diff = get_scope_diff_for_request(request_id)
    active_project = get_project_for_request(request_id)
    # Allow issuing a new revised quotation when scope changes exist, preserving the accepted quote intact.
    can_quote = latest_quote is None or latest_quote["status"] != "accepted" or bool(scope_diff.get("has_changes"))

    quote_form = {
        "price_raw": f"{float(latest_quote['price']):.2f}" if latest_quote else f"{float(record['design_base_price_snapshot']):.2f}",
        "currency": latest_quote["currency"] if latest_quote else record["currency"],
        "delivery_days_raw": str(latest_quote["delivery_days"]) if latest_quote else str(record["design_delivery_days"]),
        "work_scope": latest_quote["work_scope"] if latest_quote else "",
        "included_deliverables": latest_quote["included_deliverables"] if latest_quote else "",
        "exclusions": latest_quote["exclusions"] if latest_quote else "",
        "additional_notes": latest_quote["additional_notes"] if latest_quote else "",
    }

    return render_template(
        "freelancer_request_detail.html",
        record=record,
        quotations=quotations,
        latest_quote=latest_quote,
        can_quote=can_quote,
        requirements=requirements,
        requirement_history=req_history,
        scope_diff=scope_diff,
        active_project=active_project,
        quote_form=quote_form,
        quote_errors=[],
        allowed_statuses=ALLOWED_REQUEST_STATUSES,
        status_labels=REQUEST_STATUS_LABELS,
        currencies=SUPPORTED_CURRENCIES,
    )


@freelancer_bp.route("/freelancer/requests/<int:request_id>/status", methods=["POST"])
@role_required("freelancer")
def update_request_status_route(request_id: int) -> Any:
    """Update request workflow status strictly for the assigned freelancer."""
    if not validate_csrf_token(request.form.get("csrf_token")):
        flash("Your form session expired. Please try again.", "error")
        return redirect(url_for("freelancer.review_request", request_id=request_id))

    record = get_customization_request_by_id(request_id)
    if record is None:
        abort(404)
    if int(record["freelancer_id"]) != int(g.user["id"]):
        abort(403)

    new_status = (request.form.get("status") or "").strip().lower()
    try:
        update_customization_status(request_id, g.user["id"], new_status)
        if record.get("client_id") is not None:
            create_notification(
                user_id=int(record["client_id"]),
                event_type="project_update",
                title=f"Request #{request_id} status updated",
                body=f"{g.user['full_name']} changed status to {REQUEST_STATUS_LABELS.get(new_status, new_status)}.",
                link_url=url_for("client.view_customization_request", request_id=request_id),
            )
        flash(
            f"Request status updated to {REQUEST_STATUS_LABELS.get(new_status, new_status)}.",
            "success",
        )
    except ValueError as exc:
        flash(str(exc), "error")
    return redirect(url_for("freelancer.review_request", request_id=request_id))


@freelancer_bp.route("/freelancer/requests/<int:request_id>/quote", methods=["POST"])
@role_required("freelancer")
def submit_quotation(request_id: int) -> Any:
    """Submit a new quotation or revised version (preserving full quote history)."""
    if not validate_csrf_token(request.form.get("csrf_token")):
        flash("Your form session expired. Please try again.", "error")
        return redirect(url_for("freelancer.review_request", request_id=request_id))

    record = get_customization_request_by_id(request_id)
    if record is None:
        abort(404)
    if int(record["freelancer_id"]) != int(g.user["id"]):
        abort(403)

    quotations = list_quotations_for_request(request_id)
    latest_quote = quotations[0] if quotations else None
    scope_diff = get_scope_diff_for_request(request_id)
    if latest_quote and latest_quote["status"] == "accepted" and not scope_diff.get("has_changes"):
        flash(
            "This request already has an accepted quotation. To issue a revised quote, first record a scope change in the Requirement Approvals panel.",
            "warning",
        )
        return redirect(url_for("freelancer.review_request", request_id=request_id))

    quote_data, errors = _validate_quotation_input(request.form)
    if errors:
        return render_template(
            "freelancer_request_detail.html",
            record=record,
            quotations=quotations,
            latest_quote=latest_quote,
            can_quote=True,
            requirements=list_requirements(request_id),
            requirement_history=list_requirement_history(request_id),
            scope_diff=scope_diff,
            active_project=get_project_for_request(request_id),
            quote_form=quote_data,
            quote_errors=errors,
            allowed_statuses=ALLOWED_REQUEST_STATUSES,
            status_labels=REQUEST_STATUS_LABELS,
            currencies=SUPPORTED_CURRENCIES,
        ), 400

    try:
        created = create_quotation(
            customization_request_id=request_id,
            freelancer_id=g.user["id"],
            price=quote_data["price"],
            currency=quote_data["currency"],
            delivery_days=quote_data["delivery_days"],
            work_scope=quote_data["work_scope"],
            included_deliverables=quote_data["included_deliverables"],
            exclusions=quote_data["exclusions"],
            additional_notes=quote_data["additional_notes"],
        )
    except PermissionError:
        abort(403)
    except LookupError:
        abort(404)
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("freelancer.review_request", request_id=request_id))

    action_word = "revised" if created["version_number"] > 1 else "submitted"
    if record.get("client_id") is not None:
        create_notification(
            user_id=int(record["client_id"]),
            event_type="quotation_revised" if created["version_number"] > 1 else "new_quotation",
            title=f"Quotation v{created['version_number']} {action_word}",
            body=f"{g.user['full_name']} sent {created['currency']} {created['price']:.2f} for {record['design_title']}.",
            link_url=url_for("client.client_quotations"),
        )
    flash(
        f"Quotation v{created['version_number']} ({created['currency']} {created['price']:.2f}) {action_word} successfully.",
        "success",
    )
    return redirect(url_for("freelancer.review_request", request_id=request_id))


@freelancer_bp.route("/freelancer/quotations")
@role_required("freelancer")
def quotations_list() -> Any:
    """List all quotations (including superseded history) submitted by this freelancer."""
    quotations = list_quotations_for_freelancer(g.user["id"])
    return render_template("freelancer_quotations.html", quotations=quotations)


# ---------------------------------------------------------------------------
# Freelancer JSON APIs (authenticated, owner-scoped)
# ---------------------------------------------------------------------------

@freelancer_bp.route("/api/freelancer/analytics", methods=["GET"])
@role_required("freelancer")
def api_freelancer_analytics() -> Any:
    range_key = (request.args.get("range") or "all").strip().lower()
    granularity = (request.args.get("granularity") or "month").strip().lower()
    return jsonify(get_freelancer_analytics(g.user["id"], range_key=range_key, granularity=granularity)), 200


@freelancer_bp.route("/api/freelancer/designs", methods=["GET"])
@role_required("freelancer")
def api_my_designs() -> Any:
    designs = list_designs_for_freelancer(g.user["id"])
    return jsonify({"count": len(designs), "designs": designs}), 200


@freelancer_bp.route("/api/freelancer/requests", methods=["GET"])
@role_required("freelancer")
def api_my_requests() -> Any:
    status_filter = (request.args.get("status") or "").strip().lower()
    rows = list_customization_requests_for_freelancer(g.user["id"], status_filter=status_filter)
    return jsonify({"count": len(rows), "requests": rows}), 200


@freelancer_bp.route("/api/freelancer/requests/<int:request_id>/quote", methods=["POST"])
@role_required("freelancer")
def api_submit_quotation(request_id: int) -> Any:
    record = get_customization_request_by_id(request_id)
    if record is None:
        return jsonify({"error": "not_found", "message": "Customization request not found."}), 404
    if int(record["freelancer_id"]) != int(g.user["id"]):
        return jsonify({"error": "forbidden", "message": "You cannot quote another freelancer's request."}), 403

    existing = list_quotations_for_request(request_id)
    scope_diff = get_scope_diff_for_request(request_id)
    if existing and existing[0]["status"] == "accepted" and not scope_diff.get("has_changes"):
        return jsonify(
            {
                "error": "conflict",
                "message": "An accepted quotation already exists without a recorded scope change.",
            }
        ), 409

    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return jsonify({"error": "invalid_payload", "message": "Expected a JSON object body."}), 400

    submitted_csrf = request.headers.get("X-CSRF-Token") or payload.get("csrf_token")
    if not validate_csrf_token(submitted_csrf):
        return jsonify({"error": "csrf_error", "message": "Invalid or missing CSRF token."}), 403

    quote_data, errors = _validate_quotation_input(payload)
    if errors:
        return jsonify({"error": "validation_error", "message": " ".join(errors)}), 400

    try:
        created = create_quotation(
            customization_request_id=request_id,
            freelancer_id=g.user["id"],
            price=quote_data["price"],
            currency=quote_data["currency"],
            delivery_days=quote_data["delivery_days"],
            work_scope=quote_data["work_scope"],
            included_deliverables=quote_data["included_deliverables"],
            exclusions=quote_data["exclusions"],
            additional_notes=quote_data["additional_notes"],
        )
    except PermissionError:
        return jsonify({"error": "forbidden", "message": "Unauthorized."}), 403
    except ValueError as exc:
        return jsonify({"error": "validation_error", "message": str(exc)}), 400

    return jsonify(created), 201
