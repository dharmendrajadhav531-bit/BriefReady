"""Two separate context-grounded rule-based AI assistants:
1. ClientAssistant — helps clients describe ideas, understand terms, review briefs,
   and spot unanswered questions.
2. FreelancerAssistant — summarizes actual project requirements, flags missing info,
   helps draft quotation outlines, explains scope changes, and highlights delivery risks.

Both assistants strictly distinguish generated suggestions from confirmed decisions
and run deterministically offline (no external LLM API connected).
"""

from __future__ import annotations

import re
from typing import Any

TECHNICAL_GLOSSARY: dict[str, tuple[str, str]] = {
    "payment gateway": (
        "Payment Gateway",
        "A service (such as Stripe, Razorpay, or PayPal) that securely processes online card, UPI, or wallet payments so your website never stores raw card numbers directly.",
    ),
    "hosting": (
        "Web Hosting",
        "The server service that keeps your website files and database online 24/7 so visitors can reach your domain.",
    ),
    "domain": (
        "Domain Name",
        "Your website's human-readable address (for example, yourbrand.com), usually renewed annually through a registrar.",
    ),
    "cms": (
        "CMS (Content Management System)",
        "An admin panel that lets you update text, images, blog posts, or products yourself without editing code.",
    ),
    "seo": (
        "SEO (Search Engine Optimization)",
        "Technical and content practices (page titles, metadata, fast loading, clean headings) that help search engines understand and rank your pages.",
    ),
    "responsive": (
        "Responsive Design",
        "Layouts that automatically adapt to desktop monitors, tablets, and mobile phones so text and buttons stay usable everywhere.",
    ),
    "inventory": (
        "Inventory Management",
        "Tracking stock quantities, SKUs, and size/colour variants automatically as orders are placed so items are not oversold.",
    ),
    "ssl": (
        "SSL / HTTPS",
        "Encryption that secures data sent between a visitor's browser and your server (shown as the padlock / https://).",
    ),
    "api": (
        "API Integration",
        "A structured connection letting your website exchange data with another service (shipping couriers, payment gateways, email tools, or CRMs).",
    ),
}


def _extract_unanswered(analysis: dict[str, Any] | None) -> list[str]:
    if not analysis:
        return []
    sections = analysis.get("sections") or {}
    questions = sections.get("questions_to_ask_client") or []
    return [f"[{q.get('priority', 'Medium')}] {q.get('question', '')}" for q in questions[:6] if q.get("question")]


def _extract_confirmed_lines(analysis: dict[str, Any] | None) -> list[str]:
    if not analysis:
        return []
    sections = analysis.get("sections") or {}
    confirmed = sections.get("confirmed_requirements") or []
    return [f"[{c.get('category', 'Req')}] {c.get('detail', '')}" for c in confirmed if c.get("detail")]


def _extract_missing_lines(analysis: dict[str, Any] | None) -> list[str]:
    if not analysis:
        return []
    sections = analysis.get("sections") or {}
    missing = sections.get("missing_decisions") or []
    return [f"{m.get('item', '')}: {m.get('reason', '')}" for m in missing if m.get("item")]


def run_client_assistant(
    prompt: str,
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a grounded, non-hallucinating helper response for Clients."""
    user_q = (prompt or "").strip()
    lowered = user_q.lower()
    ctx = context or {}

    analysis = ctx.get("analysis")
    design_title = ctx.get("design_title")
    requirements = ctx.get("requirements") or []
    latest_quote = ctx.get("latest_quote")

    suggestions: list[str] = []
    confirmed_facts: list[str] = []
    title = "Client Planning Assistant (Local Rule-Based)"

    # 1. Check glossary explanation questions
    matched_terms = [val for key, val in TECHNICAL_GLOSSARY.items() if key in lowered]
    if matched_terms:
        title = "Plain-Language Technical Explanation"
        for term_name, explanation in matched_terms:
            suggestions.append(f"{term_name}: {explanation}")
        suggestions.append(
            "Suggestion (not confirmed): Ask your freelancer in project chat which exact provider or tier fits your budget before approving scope."
        )

    # 2. Check unanswered questions / missing items
    elif any(k in lowered for k in ("question", "missing", "unanswered", "clarif", "what else", "forgot", "gap")):
        title = "Open Questions & Missing Decisions"
        unanswered = _extract_unanswered(analysis)
        missing_lines = _extract_missing_lines(analysis)
        if design_title:
            confirmed_facts.append(f"Active request context: {design_title}")
        if unanswered:
            suggestions.extend(unanswered)
        elif missing_lines:
            suggestions.extend(missing_lines)
        else:
            suggestions.append(
                "No open project questions are stored in this context yet. Run AI Clarification on your idea or open a saved customization request to review tailored questions."
            )
        if requirements:
            pending = [r for r in requirements if r.get("status") in {"pending", "needs_clarification", "changed"}]
            if pending:
                confirmed_facts.append(f"{len(pending)} requirement item(s) still need approval or clarification.")

    # 3. Review brief / readiness
    elif any(k in lowered for k in ("review", "brief", "ready", "readiness", "summary", "check")):
        title = "Project Brief Review"
        if design_title:
            confirmed_facts.append(f"Selected design: {design_title}")
        conf_lines = _extract_confirmed_lines(analysis)
        if conf_lines:
            confirmed_facts.extend(conf_lines[:6])
        if analysis and analysis.get("readiness_indicator"):
            ri = analysis["readiness_indicator"]
            confirmed_facts.append(
                f"Readiness score: {ri.get('score')}% ({ri.get('overall_status')}) based on {ri.get('earned_points')}/{ri.get('max_points')} explicit criteria."
            )
        miss_lines = _extract_missing_lines(analysis)
        if miss_lines:
            suggestions.append("Resolve before requesting a final fixed quote:")
            suggestions.extend(miss_lines[:5])
        if latest_quote:
            confirmed_facts.append(
                f"Latest quotation on record: v{latest_quote.get('version_number')} — {latest_quote.get('currency')} {float(latest_quote.get('price', 0)):.2f} ({latest_quote.get('status')})."
            )
        if not confirmed_facts and not suggestions:
            suggestions.append(
                "Include at least your business type, required pages, key features, content readiness, budget range, and preferred timeline so the brief can be reviewed accurately."
            )

    # 4. Help describe website ideas
    else:
        title = "Idea Structuring Helper"
        suggestions.extend(
            [
                "State who your website is for (business type + target customers).",
                "List the exact pages you want at launch (or explicitly say pages are undecided).",
                "Describe must-have actions visitors take (browse products, buy online, book appointments, submit inquiries).",
                "Clarify content ownership (do you already have logo, photos, and text?).",
                "Mention your budget range and target launch date — or state 'To be confirmed'.",
            ]
        )
        if design_title:
            confirmed_facts.append(f"Current design context: {design_title}")
        unanswered = _extract_unanswered(analysis)
        if unanswered:
            suggestions.append("Top unanswered items from your active brief: " + unanswered[0])

    body_lines: list[str] = [title]
    if confirmed_facts:
        body_lines.append("")
        body_lines.append("Confirmed from project context:")
        body_lines.extend(f"- {line}" for line in confirmed_facts)
    if suggestions:
        body_lines.append("")
        body_lines.append("Suggestions (not confirmed decisions):")
        body_lines.extend(f"- {line}" for line in suggestions)
    body_lines.append("")
    body_lines.append("Note: Local rule-based assistant — no external LLM API is connected.")

    return {
        "assistant": "client",
        "engine": "rule_based_local",
        "llm_connected": False,
        "title": title,
        "confirmed_facts": confirmed_facts,
        "suggestions": suggestions,
        "message": "\n".join(body_lines),
        "disclaimer": "Generated suggestions are clearly separated from confirmed project decisions.",
    }


def run_freelancer_assistant(
    prompt: str,
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a grounded helper response for Freelancers reviewing requests/projects."""
    user_q = (prompt or "").strip()
    lowered = user_q.lower()
    ctx = context or {}

    analysis = ctx.get("analysis")
    record = ctx.get("request_record") or {}
    requirements = ctx.get("requirements") or []
    scope_diff = ctx.get("scope_diff") or {}
    latest_quote = ctx.get("latest_quote")

    confirmed_facts: list[str] = []
    suggestions: list[str] = []
    risks: list[str] = []
    title = "Freelancer Scope & Quote Assistant (Local Rule-Based)"

    base_price = record.get("design_base_price_snapshot")
    currency = record.get("currency") or "USD"
    delivery_days = record.get("design_delivery_days") or 14
    design_title = record.get("design_title") or ctx.get("design_title")

    # 1. Draft quotation outline
    if any(k in lowered for k in ("quote", "quotation", "draft", "proposal", "price", "estimate")):
        title = "Suggested Quotation Outline (Draft Only)"
        if design_title:
            confirmed_facts.append(f"Design listing: {design_title}")
        if base_price is not None:
            confirmed_facts.append(f"Authoritative base price snapshot: {currency} {float(base_price):.2f} (est. {delivery_days} days)")
        if latest_quote:
            confirmed_facts.append(
                f"Prior latest quote: v{latest_quote.get('version_number')} — {latest_quote.get('currency')} {float(latest_quote.get('price', 0)):.2f} ({latest_quote.get('status')})"
            )

        suggestions.append("Work scope: Restate only confirmed requirements plus explicitly agreed customizations.")
        conf_lines = _extract_confirmed_lines(analysis)
        if conf_lines:
            suggestions.append("Confirmed items to reference in deliverables: " + "; ".join(conf_lines[:4]))
        missing_lines = _extract_missing_lines(analysis)
        if missing_lines:
            suggestions.append("Exclusions suggestion: List undecided items (e.g., paid plugins, hosting, copywriting, unconfirmed gateways) explicitly under Exclusions.")
        if scope_diff.get("has_changes"):
            suggestions.append(
                f"Scope-change alert: {scope_diff.get('summary')} Issue a new quotation version rather than altering the previously accepted price."
            )
        suggestions.append("Pricing decision stays 100% yours — this assistant never sets or modifies quotation amounts.")

    # 2. Scope changes explanation
    elif any(k in lowered for k in ("scope", "change", "diff", "delta", "revision")):
        title = "Scope-Change Assessment"
        if scope_diff.get("has_baseline"):
            confirmed_facts.append(str(scope_diff.get("summary") or ""))
            for note in scope_diff.get("impact_notes") or []:
                suggestions.append(note)
            if scope_diff.get("new_requirements"):
                risks.append(f"{len(scope_diff['new_requirements'])} unquoted new requirement(s) could cause scope creep if started before approval.")
            if scope_diff.get("modified_requirements"):
                risks.append(f"{len(scope_diff['modified_requirements'])} modified requirement(s) alter previously accepted specifications.")
        else:
            suggestions.append(
                "No accepted quotation baseline exists yet for this request. Confirm pending requirements before issuing your final fixed quotation."
            )

    # 3. Risks & missing info
    elif any(k in lowered for k in ("risk", "missing", "delay", "warn", "gap", "blocker")):
        title = "Delivery Risks & Missing Information"
        miss_lines = _extract_missing_lines(analysis)
        if miss_lines:
            risks.extend(miss_lines[:6])
        if analysis and analysis.get("assumptions_requiring_confirmation"):
            for item in analysis["assumptions_requiring_confirmation"][:4]:
                risks.append(f"[{item.get('risk', 'Medium')} risk] {item.get('topic')}: {item.get('assumption')}")
        pending_reqs = [r for r in requirements if r.get("status") in {"pending", "needs_clarification", "changed"}]
        if pending_reqs:
            risks.append(f"{len(pending_reqs)} requirement(s) in approval tracker are not yet Accepted.")
        if not risks:
            suggestions.append("No major missing items flagged by local rules. Still verify assets, hosting access, and revision count before starting work.")

    # 4. General summary of actual project requirements
    else:
        title = "Actual Project Requirements Summary"
        if design_title:
            confirmed_facts.append(f"Design: {design_title} (base snapshot: {currency} {float(base_price):.2f})" if base_price is not None else f"Design: {design_title}")
        conf_lines = _extract_confirmed_lines(analysis)
        if conf_lines:
            confirmed_facts.extend(conf_lines[:6])
        if requirements:
            status_counts: dict[str, int] = {}
            for r in requirements:
                st = str(r.get("status") or "pending")
                status_counts[st] = status_counts.get(st, 0) + 1
            confirmed_facts.append("Approval statuses: " + ", ".join(f"{k}: {v}" for k, v in sorted(status_counts.items())))
        unanswered = _extract_unanswered(analysis)
        if unanswered:
            suggestions.append("Clarify next with the client:")
            suggestions.extend(unanswered[:4])
        if scope_diff.get("has_changes"):
            risks.append(str(scope_diff.get("summary") or "Scope changes detected."))

    body_lines: list[str] = [title]
    if confirmed_facts:
        body_lines.append("")
        body_lines.append("Confirmed from database context:")
        body_lines.extend(f"- {line}" for line in confirmed_facts)
    if risks:
        body_lines.append("")
        body_lines.append("Potential risks / blockers:")
        body_lines.extend(f"- {line}" for line in risks)
    if suggestions:
        body_lines.append("")
        body_lines.append("Suggestions (review before quoting/sending):")
        body_lines.extend(f"- {line}" for line in suggestions)
    body_lines.append("")
    body_lines.append("Note: Local rule-based assistant — no external LLM API is connected.")

    return {
        "assistant": "freelancer",
        "engine": "rule_based_local",
        "llm_connected": False,
        "title": title,
        "confirmed_facts": confirmed_facts,
        "risks": risks,
        "suggestions": suggestions,
        "message": "\n".join(body_lines),
        "disclaimer": "All suggestions are advisory drafts. Pricing and scope commitments remain under freelancer and client control.",
    }
