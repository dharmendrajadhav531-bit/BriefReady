"""Deterministic Scope-Change Intelligence engine.

Compares the current active project requirements against a previously accepted
baseline snapshot and explains potential scope effects without ever changing
an agreed quotation price automatically.
"""

from __future__ import annotations

from typing import Any


def _normalize_desc(text: str) -> str:
    return " ".join((text or "").strip().lower().split())


def compute_scope_diff(
    baseline_requirements: list[dict[str, Any]] | None,
    current_requirements: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare current requirements vs the accepted baseline snapshot."""
    if baseline_requirements is None:
        return {
            "has_baseline": False,
            "has_changes": False,
            "summary": "No accepted quotation baseline exists yet. Scope-change comparison activates once a quotation is accepted.",
            "new_requirements": [],
            "removed_requirements": [],
            "modified_requirements": [],
            "unchanged_approved": [],
            "impact_notes": [],
            "requires_revised_quote": False,
        }

    base_by_id: dict[int, dict[str, Any]] = {}
    for item in baseline_requirements:
        req_id = item.get("id")
        if req_id is not None:
            base_by_id[int(req_id)] = item

    curr_by_id: dict[int, dict[str, Any]] = {}
    for item in current_requirements:
        if item.get("is_active", True) and item.get("id") is not None:
            curr_by_id[int(item["id"])] = item

    new_reqs: list[dict[str, Any]] = []
    removed_reqs: list[dict[str, Any]] = []
    modified_reqs: list[dict[str, Any]] = []
    unchanged_approved: list[dict[str, Any]] = []

    # Detect added & modified requirements
    for req_id, curr in curr_by_id.items():
        if req_id not in base_by_id:
            new_reqs.append(
                {
                    "id": req_id,
                    "category": curr.get("category", "General"),
                    "description": curr.get("description", ""),
                    "status": curr.get("status", "pending"),
                    "version": curr.get("version", 1),
                }
            )
            continue

        base = base_by_id[req_id]
        desc_changed = _normalize_desc(curr.get("description", "")) != _normalize_desc(base.get("description", ""))
        cat_changed = (curr.get("category") or "").strip().lower() != (base.get("category") or "").strip().lower()
        marked_changed = curr.get("status") == "changed"
        if desc_changed or cat_changed or marked_changed:
            modified_reqs.append(
                {
                    "id": req_id,
                    "category": curr.get("category", "General"),
                    "previous_description": base.get("description", ""),
                    "current_description": curr.get("description", ""),
                    "previous_version": base.get("version", 1),
                    "current_version": curr.get("version", 1),
                    "status": curr.get("status", "changed"),
                }
            )
        else:
            unchanged_approved.append(
                {
                    "id": req_id,
                    "category": curr.get("category", "General"),
                    "description": curr.get("description", ""),
                    "version": curr.get("version", 1),
                    "status": curr.get("status", "accepted"),
                }
            )

    # Detect removed requirements (present in baseline, no longer active)
    for req_id, base in base_by_id.items():
        if req_id not in curr_by_id:
            removed_reqs.append(
                {
                    "id": req_id,
                    "category": base.get("category", "General"),
                    "description": base.get("description", ""),
                    "baseline_version": base.get("version", 1),
                }
            )

    has_changes = bool(new_reqs or removed_reqs or modified_reqs)
    impact_notes: list[str] = []
    if new_reqs:
        impact_notes.append(
            f"{len(new_reqs)} new requirement(s) added outside the accepted baseline. "
            "Confirm effort and whether delivery timeline or quotation needs revision."
        )
    if modified_reqs:
        impact_notes.append(
            f"{len(modified_reqs)} agreed requirement(s) modified. Original wording is preserved in history; "
            "previous quotation amounts remain locked until a revised quote is explicitly accepted."
        )
    if removed_reqs:
        impact_notes.append(
            f"{len(removed_reqs)} baseline requirement(s) removed or archived. Clarify if scope reduction changes deliverables."
        )
    if not has_changes:
        impact_notes.append(
            "All current active requirements match the previously accepted baseline."
        )

    summary = (
        f"Scope delta: {len(new_reqs)} new, {len(modified_reqs)} modified, "
        f"{len(removed_reqs)} removed, {len(unchanged_approved)} unchanged approved."
    )

    return {
        "has_baseline": True,
        "has_changes": has_changes,
        "summary": summary,
        "new_requirements": new_reqs,
        "removed_requirements": removed_reqs,
        "modified_requirements": modified_reqs,
        "unchanged_approved": unchanged_approved,
        "impact_notes": impact_notes,
        "requires_revised_quote": bool(new_reqs or modified_reqs),
        "pricing_integrity_note": (
            "Agreed quotation prices never change automatically. If scope changes affect cost or "
            "timeline, the freelancer must issue a new quotation version for the client to accept or decline."
        ),
    }
