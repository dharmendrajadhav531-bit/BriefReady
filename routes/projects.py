"""Shared Project Workspace routes (activated strictly after quotation acceptance)."""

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
from models.notification import create_notification
from models.project import (
    MILESTONE_STATUSES,
    PROJECT_STATUS_LABELS,
    PROJECT_STATUS_ORDER,
    add_project_file,
    add_project_milestone,
    add_project_update,
    get_project_by_id,
    get_project_file_for_user,
    list_project_files,
    list_project_milestones,
    list_project_updates,
    list_projects_for_user,
    update_milestone_status,
    update_project_status,
    user_can_access_project,
)
from models.quotation import list_quotations_for_request
from models.requirement import (
    get_scope_diff_for_request,
    list_requirement_history,
    list_requirements,
)
from routes.auth import login_required, validate_csrf_token
from services.uploads import resolve_private_attachment_path, save_private_attachment

projects_bp = Blueprint("projects", __name__)


def _other_project_user(project: dict[str, Any], current_user_id: int) -> int | None:
    if int(project["client_id"]) == int(current_user_id):
        return int(project["freelancer_id"]) if project.get("freelancer_id") else None
    return int(project["client_id"])


@projects_bp.route("/projects/", methods=["GET"])
@login_required
def list_projects() -> Any:
    projects = list_projects_for_user(g.user["id"], g.user["role"])
    if request.args.get("format") == "json" or (
        request.accept_mimetypes.best == "application/json"
        and not request.accept_mimetypes.accept_html
    ):
        return jsonify({"count": len(projects), "projects": projects}), 200
    return render_template("projects_list.html", projects=projects)


@projects_bp.route("/projects/<int:project_id>", methods=["GET"])
@login_required
def workspace(project_id: int) -> Any:
    project = get_project_by_id(project_id)
    if project is None:
        abort(404)
    if not user_can_access_project(project, g.user["id"]):
        abort(403)

    req_id = project.get("customization_request_id")
    request_record = get_customization_request_by_id(int(req_id)) if req_id else None
    quotations = list_quotations_for_request(int(req_id)) if req_id else []
    requirements = list_requirements(int(req_id)) if req_id else []
    req_history = list_requirement_history(int(req_id)) if req_id else []
    scope_diff = get_scope_diff_for_request(int(req_id)) if req_id else {"has_baseline": False, "has_changes": False}
    milestones = list_project_milestones(project_id)
    updates = list_project_updates(project_id)
    files = list_project_files(project_id)
    reference_images = [f for f in files if f["file_kind"] == "reference_image"]
    shared_files = [f for f in files if f["file_kind"] != "reference_image"]
    pending_decisions = [r for r in requirements if r["status"] in ("pending", "needs_clarification", "changed")]

    return render_template(
        "project_workspace.html",
        project=project,
        request_record=request_record,
        quotations=quotations,
        requirements=requirements,
        requirement_history=req_history,
        scope_diff=scope_diff,
        pending_decisions=pending_decisions,
        milestones=milestones,
        updates=updates,
        reference_images=reference_images,
        shared_files=shared_files,
        status_order=PROJECT_STATUS_ORDER,
        status_labels=PROJECT_STATUS_LABELS,
        milestone_statuses=MILESTONE_STATUSES,
    )


@projects_bp.route("/projects/<int:project_id>/status", methods=["POST"])
@login_required
def update_status(project_id: int) -> Any:
    if not validate_csrf_token(request.form.get("csrf_token")):
        flash("Session expired. Please try again.", "error")
        return redirect(url_for("projects.workspace", project_id=project_id))

    project = get_project_by_id(project_id)
    if project is None:
        abort(404)
    if not user_can_access_project(project, g.user["id"]):
        abort(403)

    new_status = (request.form.get("status") or "").strip().lower()
    if new_status not in PROJECT_STATUS_ORDER:
        flash("Please choose a valid project stage.", "error")
        return redirect(url_for("projects.workspace", project_id=project_id))

    # Only freelancer moves build stages; client can approve completed / request revisions
    if g.user["role"] == "client" and new_status not in ("client_review", "revisions", "completed"):
        abort(403)

    updated = update_project_status(project_id, new_status)
    other_id = _other_project_user(project, g.user["id"])
    create_notification(
        user_id=other_id,
        event_type="project_update",
        title=f"Project status: {updated['status_label']}",
        body=f"{g.user['full_name']} updated {project['title']}.",
        link_url=url_for("projects.workspace", project_id=project_id),
    )
    flash(f"Project stage updated to {updated['status_label']}.", "success")
    return redirect(url_for("projects.workspace", project_id=project_id))


@projects_bp.route("/projects/<int:project_id>/milestones", methods=["POST"])
@login_required
def create_milestone(project_id: int) -> Any:
    if not validate_csrf_token(request.form.get("csrf_token")):
        flash("Session expired. Please try again.", "error")
        return redirect(url_for("projects.workspace", project_id=project_id))

    project = get_project_by_id(project_id)
    if project is None:
        abort(404)
    if not user_can_access_project(project, g.user["id"]):
        abort(403)

    try:
        m = add_project_milestone(
            project_id,
            title=request.form.get("title") or "",
            description=request.form.get("description") or "",
            due_date=request.form.get("due_date") or None,
        )
        create_notification(
            user_id=_other_project_user(project, g.user["id"]),
            event_type="project_update",
            title=f"New milestone: {m['title']}",
            body=f"Added to {project['title']}.",
            link_url=url_for("projects.workspace", project_id=project_id),
        )
        flash("Milestone added.", "success")
    except ValueError as exc:
        flash(str(exc), "error")
    return redirect(url_for("projects.workspace", project_id=project_id))


@projects_bp.route("/projects/<int:project_id>/milestones/<int:milestone_id>/status", methods=["POST"])
@login_required
def change_milestone_status(project_id: int, milestone_id: int) -> Any:
    if not validate_csrf_token(request.form.get("csrf_token")):
        flash("Session expired. Please try again.", "error")
        return redirect(url_for("projects.workspace", project_id=project_id))

    project = get_project_by_id(project_id)
    if project is None:
        abort(404)
    if not user_can_access_project(project, g.user["id"]):
        abort(403)

    status = (request.form.get("status") or "").strip().lower()
    try:
        update_milestone_status(milestone_id, project_id, status)
        flash("Milestone status updated.", "success")
    except ValueError as exc:
        flash(str(exc), "error")
    return redirect(url_for("projects.workspace", project_id=project_id))


@projects_bp.route("/projects/<int:project_id>/updates", methods=["POST"])
@login_required
def post_update(project_id: int) -> Any:
    if not validate_csrf_token(request.form.get("csrf_token")):
        flash("Session expired. Please try again.", "error")
        return redirect(url_for("projects.workspace", project_id=project_id))

    project = get_project_by_id(project_id)
    if project is None:
        abort(404)
    if not user_can_access_project(project, g.user["id"]):
        abort(403)

    raw_pct = request.form.get("progress_percent") or str(project.get("progress_percent") or 0)
    try:
        pct = int(raw_pct)
    except ValueError:
        pct = int(project.get("progress_percent") or 0)

    try:
        upd = add_project_update(
            project_id=project_id,
            author_id=g.user["id"],
            body=request.form.get("body") or "",
            progress_percent=pct,
            status_snapshot=str(project["status"]),
        )
        create_notification(
            user_id=_other_project_user(project, g.user["id"]),
            event_type="project_update",
            title=f"Progress update ({upd['progress_percent']}%)",
            body=upd["body"][:120],
            link_url=url_for("projects.workspace", project_id=project_id),
        )
        flash("Progress update posted.", "success")
    except ValueError as exc:
        flash(str(exc), "error")
    return redirect(url_for("projects.workspace", project_id=project_id))


@projects_bp.route("/projects/<int:project_id>/files", methods=["POST"])
@login_required
def upload_file(project_id: int) -> Any:
    if not validate_csrf_token(request.form.get("csrf_token")):
        flash("Session expired. Please try again.", "error")
        return redirect(url_for("projects.workspace", project_id=project_id))

    project = get_project_by_id(project_id)
    if project is None:
        abort(404)
    if not user_can_access_project(project, g.user["id"]):
        abort(403)

    file_storage = request.files.get("file")
    if file_storage is None or not (file_storage.filename or "").strip():
        flash("Please choose a file to upload.", "error")
        return redirect(url_for("projects.workspace", project_id=project_id))

    meta, err = save_private_attachment(file_storage, subdir="projects")
    if err or meta is None:
        flash(err or "Unable to save file.", "error")
        return redirect(url_for("projects.workspace", project_id=project_id))

    file_kind = request.form.get("file_kind") or ("reference_image" if meta["is_image"] else "shared_file")
    if file_kind == "reference_image" and not meta["is_image"]:
        file_kind = "shared_file"

    add_project_file(
        project_id=project_id,
        uploader_id=g.user["id"],
        file_kind=file_kind,
        meta=meta,
        caption=request.form.get("caption") or "",
    )
    create_notification(
        user_id=_other_project_user(project, g.user["id"]),
        event_type="project_update",
        title="New file shared in workspace",
        body=f"{g.user['full_name']} uploaded {meta['original_filename']}.",
        link_url=url_for("projects.workspace", project_id=project_id),
    )
    flash(f"Uploaded {meta['original_filename']}.", "success")
    return redirect(url_for("projects.workspace", project_id=project_id))


@projects_bp.route("/project-files/<int:file_id>", methods=["GET"])
@login_required
def download_project_file(file_id: int) -> Any:
    record = get_project_file_for_user(file_id, g.user["id"])
    if record is None:
        abort(404)
    path = resolve_private_attachment_path(record["stored_filename"], subdir="projects")
    if path is None:
        abort(404)
    as_attachment = not bool(record["is_image"]) or request.args.get("download") == "1"
    return send_file(
        path,
        mimetype=record["mime_type"],
        as_attachment=as_attachment,
        download_name=record["original_filename"],
    )


@projects_bp.route("/api/projects/<int:project_id>/scope-diff", methods=["GET"])
@login_required
def api_project_scope_diff(project_id: int) -> Any:
    project = get_project_by_id(project_id)
    if project is None:
        return jsonify({"error": "not_found", "message": "Project not found."}), 404
    if not user_can_access_project(project, g.user["id"]):
        return jsonify({"error": "forbidden", "message": "Unauthorized."}), 403
    req_id = project.get("customization_request_id")
    if not req_id:
        return jsonify({"has_baseline": False, "has_changes": False}), 200
    return jsonify(get_scope_diff_for_request(int(req_id))), 200
