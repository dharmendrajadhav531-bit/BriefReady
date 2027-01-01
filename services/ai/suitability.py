"""Explainable design suitability comparison grounded strictly in real listing data.

Never invents scores, ratings, or claims that a design supports features it does not list.
"""

from __future__ import annotations

import re
from typing import Any

KEYWORD_TOKEN_RE = re.compile(r"[a-z0-9]{3,}", re.IGNORECASE)
STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "have", "will", "your",
        "need", "want", "make", "website", "site", "page", "pages", "should", "would",
        "about", "into", "also", "more", "some", "been", "they", "them", "like", "just",
        "not", "but", "can", "are", "was", "were", "our", "all", "new", "use", "using",
        "how", "many", "my", "me", "customers", "users", "clients", "business",
    }
)


def _extract_terms(text: str) -> list[str]:
    tokens = KEYWORD_TOKEN_RE.findall((text or "").lower())
    seen: set[str] = set()
    terms: list[str] = []
    for tok in tokens:
        if tok in STOPWORDS or tok in seen:
            continue
        seen.add(tok)
        terms.append(tok)
    return terms


def _design_corpus(design: dict[str, Any]) -> str:
    parts: list[str] = [
        str(design.get("title") or ""),
        str(design.get("category") or ""),
        str(design.get("summary") or ""),
        str(design.get("description") or ""),
        " ".join(design.get("included_pages") or []),
        " ".join(design.get("features") or []),
        " ".join(design.get("technologies") or []),
        str(design.get("freelancer_skills") or ""),
    ]
    return " ".join(parts).lower()


def _listed_text_items(design: dict[str, Any]) -> list[str]:
    items: list[str] = []
    items.extend(str(x) for x in (design.get("included_pages") or []))
    items.extend(str(x) for x in (design.get("features") or []))
    items.extend(str(x) for x in (design.get("technologies") or []))
    return items


def analyze_design_suitability(
    designs: list[dict[str, Any]],
    requirement_text: str = "",
    max_budget: float | None = None,
    max_days: int | None = None,
) -> dict[str, Any]:
    """Compare shortlisted designs transparently against explicit requirement terms."""
    terms = _extract_terms(requirement_text)
    comparisons: list[dict[str, Any]] = []

    for design in designs:
        corpus = _design_corpus(design)
        listed_items = _listed_text_items(design)

        matched_terms = [term for term in terms if re.search(rf"\b{re.escape(term)}", corpus)]
        unmatched_terms = [term for term in terms if term not in matched_terms]

        matched_evidence: list[str] = []
        for item in listed_items:
            lowered = item.lower()
            if any(term in lowered for term in matched_terms):
                matched_evidence.append(item)

        price = float(design.get("base_price") or 0.0)
        delivery_days = int(design.get("delivery_days") or 0)
        currency = str(design.get("currency") or "USD")

        budget_note = "No maximum budget entered for comparison."
        budget_status = "neutral"
        if max_budget is not None:
            if price <= max_budget:
                budget_note = f"Base price {currency} {price:.2f} is within your entered max ({max_budget:.2f})."
                budget_status = "match"
            else:
                diff = price - max_budget
                budget_note = f"Base price {currency} {price:.2f} exceeds entered max ({max_budget:.2f}) by {diff:.2f}."
                budget_status = "exceeds"

        timeline_note = "No target delivery limit entered for comparison."
        timeline_status = "neutral"
        if max_days is not None:
            if delivery_days <= max_days:
                timeline_note = f"Estimated {delivery_days} days meets your target ({max_days} days)."
                timeline_status = "match"
            else:
                timeline_note = f"Estimated {delivery_days} days is {delivery_days - max_days} day(s) longer than target ({max_days} days)."
                timeline_status = "exceeds"

        strengths: list[str] = []
        if matched_terms:
            strengths.append(
                f"Explicitly mentions {len(matched_terms)}/{len(terms)} requirement keyword(s): {', '.join(matched_terms[:8])}."
            )
        if design.get("included_pages"):
            strengths.append(f"Lists {len(design['included_pages'])} included page(s).")
        if design.get("features"):
            strengths.append(f"Lists {len(design['features'])} stated feature(s).")
        if design.get("demo_url"):
            strengths.append("Includes a live external demo URL.")

        gaps: list[str] = []
        if unmatched_terms:
            gaps.append(
                "Requirement keywords not explicitly listed in this design: "
                + ", ".join(unmatched_terms[:8])
                + ". Confirm customization feasibility with the freelancer."
            )
        if budget_status == "exceeds":
            gaps.append(budget_note)
        if timeline_status == "exceeds":
            gaps.append(timeline_note)
        if not design.get("features"):
            gaps.append("No detailed feature list published — confirm included scope before ordering.")

        comparisons.append(
            {
                "design_id": design["id"],
                "title": design["title"],
                "category": design["category"],
                "matched_terms": matched_terms,
                "unmatched_terms": unmatched_terms,
                "matched_evidence": matched_evidence[:6],
                "budget_status": budget_status,
                "budget_note": budget_note,
                "timeline_status": timeline_status,
                "timeline_note": timeline_note,
                "strengths": strengths,
                "gaps": gaps,
                "customization_scope": (
                    "Customizations beyond listed pages, features, and technologies require "
                    "explicit freelancer confirmation and quotation."
                ),
            }
        )

    return {
        "has_requirements": bool(terms),
        "requirement_keywords": terms[:20],
        "method_note": (
            "Suitability comparison checks strictly for literal matches against each design's "
            "published title, category, description, included pages, features, technologies, and "
            "freelancer skills. No artificial ratings or scores are invented."
        ),
        "comparisons": comparisons,
    }
