"""Transparent AI requirement intelligence extensions (local rule-based).

Provides:
1. Assumptions requiring confirmation (never auto-marked as confirmed).
2. Priority labels for clarification questions (High / Medium / Low).
3. Transparent 7-criteria Project Readiness Indicator with formula explanation.
"""

from __future__ import annotations

import re
from typing import Any

SELLING_INTENT_RE = re.compile(
    r"\b(sell(?:ing)?\s+(?:products?|items?|clothes?|clothing|apparel|goods|online)|"
    r"e-?commerce|online\s+store|online\s+shop|checkout|shopping\s+cart|add\s+to\s+cart|"
    r"buy\s+online|accept\s+orders?|payments?)\b",
    re.IGNORECASE,
)

ECOMMERCE_TOPIC_CHECKS: list[tuple[str, str, str, str, str]] = [
    (
        "payment_gateway",
        r"\b(stripe|paypal|razorpay|payment\s+gateway|upi|credit\s+card|debit\s+card|cod|cash\s+on\s+delivery)\b",
        "Payment gateway integration",
        "Online selling requires choosing payment methods (e.g., Stripe, Razorpay, PayPal, or COD). Do not assume one is included.",
        "Which payment gateway(s) and currencies should checkout support (e.g., Stripe, Razorpay, PayPal, cash on delivery)?",
    ),
    (
        "customer_accounts",
        r"\b(user\s+accounts?|customer\s+accounts?|login|sign\s*up|order\s+history|wishlist|guest\s+checkout)\b",
        "Customer accounts & login",
        "It is unconfirmed whether shoppers check out as guests or need registered accounts with order history.",
        "Should customers be required to create accounts to order, or is guest checkout sufficient?",
    ),
    (
        "inventory_management",
        r"\b(inventory|stock|sku|variant|sizes?|colou?rs?\s+variants?|out\s+of\s+stock)\b",
        "Inventory & product variants",
        "Variant handling (sizes, colours) and real-time stock tracking materially change development effort.",
        "Do you need inventory tracking, SKU management, and size/colour variants per product?",
    ),
    (
        "shipping_integration",
        r"\b(shipping|delivery\s+(?:fee|rate|zone|partner)|shiprocket|fedex|dhl|pickup|tracking|returns?)\b",
        "Shipping, taxes & returns",
        "Delivery zones, shipping rates, tax rules, and return workflows are not specified yet.",
        "How should shipping rates, taxes, courier integrations, and return/refund policies be handled?",
    ),
    (
        "product_catalogue",
        r"\b(\d+\s*products?|catalog(?:ue)?\s+size|categories|collections?|search|filter(?:s|ing)?)\b",
        "Product catalogue structure",
        "Catalogue size, categories, filters, and search behaviour are not yet defined.",
        "Roughly how many products and categories will launch initially, and do shoppers need search/filtering?",
    ),
    (
        "content_responsibilities",
        r"\b(photography|product\s+photos?|copywriting|descriptions?|logo|branding|i\s+have\s+(?:photos?|images?|content))\b",
        "Content & media responsibilities",
        "Ownership of product photography, descriptions, sizing guides, and policy pages is not stated.",
        "Will you provide product photos, copy, brand guidelines, and legal/policy text, or should the freelancer help produce them?",
    ),
]


def _classify_question_priority(category: str, question_text: str) -> str:
    cat = (category or "").lower()
    q = (question_text or "").lower()
    if any(k in cat for k in ("budget", "scope", "payment", "e-commerce", "checkout", "functionality", "core")):
        return "High"
    if any(k in q for k in ("payment gateway", "checkout", "budget", "how many pages", "inventory", "shipping", "deadline", "timeline")):
        return "High"
    if any(k in cat for k in ("pages", "timeline", "content", "inventory", "shipping", "accounts", "auth")):
        return "Medium"
    if any(k in q for k in ("brand", "colour", "color", "font", "reference", "logo", "hosting", "domain")):
        return "Low"
    return "Medium"


def enrich_questions_and_assumptions(
    raw_text: str,
    confirmed: list[dict[str, str]],
    unclear: list[dict[str, str]],
    missing: list[dict[str, str]],
    questions: list[dict[str, str]],
    detected_context: dict[str, Any],
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Attach explicit priority tags to questions and extract unconfirmed assumptions."""
    text = raw_text or ""
    assumptions: list[dict[str, str]] = []
    seen_assumptions: set[str] = set()
    seen_questions = {q.get("question", "").strip().lower() for q in questions}

    def add_assumption(topic: str, assumption: str, risk: str, confirmation_question: str) -> None:
        key = topic.lower()
        if key in seen_assumptions:
            return
        seen_assumptions.add(key)
        assumptions.append(
            {
                "topic": topic,
                "assumption": assumption,
                "status": "Requires confirmation",
                "risk": risk,
                "confirmation_question": confirmation_question,
            }
        )

    is_selling = bool(SELLING_INTENT_RE.search(text)) or (
        "clothing" in str(detected_context.get("business_type") or "").lower()
        and bool(re.search(r"\b(sell|shop|store|buy|order|price|cart)\b", text, re.IGNORECASE))
    )

    if is_selling:
        for _key, pattern, topic, assumption_text, question_text in ECOMMERCE_TOPIC_CHECKS:
            if not re.search(pattern, text, re.IGNORECASE):
                add_assumption(
                    topic=topic,
                    assumption=assumption_text,
                    risk="High" if _key in {"payment_gateway", "inventory_management", "shipping_integration"} else "Medium",
                    confirmation_question=question_text,
                )
                qkey = question_text.strip().lower()
                if qkey not in seen_questions:
                    seen_questions.add(qkey)
                    questions.append(
                        {
                            "category": topic,
                            "question": question_text,
                            "why_it_matters": assumption_text,
                            "priority": "High" if _key in {"payment_gateway", "inventory_management", "shipping_integration", "product_catalogue"} else "Medium",
                        }
                    )

        # Ensure required pages assumption appears when pages are unspecified
        pages_val = str(detected_context.get("pages_summary") or "")
        if not pages_val or "to be confirmed" in pages_val.lower():
            add_assumption(
                topic="Required pages & sitemap",
                assumption="A standard storefront needs pages such as Home, Shop/Collection, Product Detail, Cart/Checkout, About, Contact, and Policy pages — not confirmed yet.",
                risk="Medium",
                confirmation_question="Which exact pages do you need at launch (e.g., Home, Shop, Product Detail, Cart/Checkout, About, Contact, Privacy/Refund policies)?",
            )

    # Generic unconfirmed assumptions derived from missing/unclear items
    if str(detected_context.get("budget") or "").lower().startswith("to be confirmed"):
        add_assumption(
            topic="Budget range",
            assumption="Project budget is unconfirmed; quotations cannot be accurately calibrated to a target tier yet.",
            risk="High",
            confirmation_question="What rough budget range or ceiling are you planning for design and development?",
        )

    if str(detected_context.get("timeline") or "").lower().startswith("to be confirmed"):
        add_assumption(
            topic="Target launch timeline",
            assumption="No launch date or milestone expectation is confirmed; delivery schedules remain open.",
            risk="Medium",
            confirmation_question="Do you have a target launch date or preferred delivery timeframe?",
        )

    has_content_mention = any("content" in (c.get("category") or "").lower() or "brand" in (c.get("detail") or "").lower() for c in confirmed)
    if not has_content_mention and "content responsibilities" not in seen_assumptions:
        add_assumption(
            topic="Content & asset readiness",
            assumption="Assuming content (logo, text, imagery) is supplied by the client unless copywriting or design assets are added to scope.",
            risk="Medium",
            confirmation_question="Will you supply all website copy, logos, and images, or do you need help creating them?",
        )

    if any("mobile" not in (c.get("detail") or "").lower() for c in confirmed) and not re.search(r"\b(responsive|mobile[- ]first|mobile)\b", text, re.IGNORECASE):
        add_assumption(
            topic="Responsive device support",
            assumption="Modern websites are commonly expected to work on desktop, tablet, and mobile — confirm if specific mobile-first flows are required.",
            risk="Low",
            confirmation_question="Should the layout be optimized equally for mobile and desktop, or prioritized for mobile shoppers first?",
        )

    # Ensure every question carries an explicit priority and sort High -> Medium -> Low
    priority_rank = {"High": 0, "Medium": 1, "Low": 2}
    enriched_questions: list[dict[str, str]] = []
    for q in questions:
        priority = q.get("priority") or _classify_question_priority(q.get("category", ""), q.get("question", ""))
        enriched_questions.append({**q, "priority": priority})
    enriched_questions.sort(key=lambda item: priority_rank.get(item.get("priority", "Medium"), 1))

    # Avoid unused parameter warning while keeping signature descriptive
    _ = unclear, missing
    return enriched_questions, assumptions


def compute_readiness_indicator(
    raw_text: str,
    confirmed: list[dict[str, str]],
    unclear: list[dict[str, str]],
    missing: list[dict[str, str]],
    detected_context: dict[str, Any],
) -> dict[str, Any]:
    """Compute a transparent 7-criteria readiness indicator from explicit evidence."""
    text = (raw_text or "").strip()
    missing_text = " ".join((m.get("item") or "") + " " + (m.get("reason") or "") for m in missing).lower()
    unclear_text = " ".join((u.get("topic") or "") + " " + (u.get("issue") or "") for u in unclear).lower()
    confirmed_cats = " ".join((c.get("category") or "") + " " + (c.get("detail") or "") for c in confirmed).lower()

    def criterion(
        key: str,
        label: str,
        status: str,
        evidence: str,
    ) -> dict[str, Any]:
        points_map = {
            "Confirmed": 1.0,
            "Partially Confirmed": 0.5,
            "To Be Discussed": 0.0,
            "Missing": 0.0,
        }
        return {
            "key": key,
            "label": label,
            "status": status,
            "points": points_map[status],
            "max_points": 1.0,
            "evidence": evidence,
        }

    # 1. Project purpose
    biz = str(detected_context.get("business_type") or "")
    if biz and "to be confirmed" not in biz.lower():
        purpose = criterion("purpose", "Project purpose", "Confirmed", f"Detected domain/purpose: {biz}.")
    elif len(text.split()) >= 6:
        purpose = criterion("purpose", "Project purpose", "Partially Confirmed", "General website intent stated, but business/domain type is not explicit.")
    else:
        purpose = criterion("purpose", "Project purpose", "Missing", "Business goal or website purpose is not yet described.")

    # 2. Required pages
    pages_summary = str(detected_context.get("pages_summary") or "")
    has_explicit_pages = bool(pages_summary and "to be confirmed" not in pages_summary.lower())
    pages_undecided = bool(re.search(r"haven['’]?t decided|not sure|tbd", text, re.IGNORECASE) and "page" in text.lower())
    if has_explicit_pages and not pages_undecided:
        pages_c = criterion("pages", "Required pages", "Confirmed", f"Explicitly stated: {pages_summary}.")
    elif has_explicit_pages or "page" in confirmed_cats:
        pages_c = criterion("pages", "Required pages", "Partially Confirmed", "Some page details mentioned; final sitemap still needs confirmation.")
    elif pages_undecided or "pages" in missing_text:
        pages_c = criterion("pages", "Required pages", "To Be Discussed", "Pages/sitemap were left open or undecided.")
    else:
        pages_c = criterion("pages", "Required pages", "Missing", "No page list or page count specified.")

    # 3. Functional requirements
    feat_count = sum(1 for c in confirmed if "feature" in (c.get("category") or "").lower() or "integration" in (c.get("category") or "").lower())
    has_func_unclear = any(k in unclear_text for k in ("payment", "catalog", "e-commerce", "checkout", "booking", "account", "contact"))
    if feat_count >= 2 and not has_func_unclear:
        func_c = criterion("functional", "Functional requirements", "Confirmed", f"{feat_count} functional/integration requirement(s) stated clearly.")
    elif feat_count >= 1 or has_func_unclear:
        func_c = criterion("functional", "Functional requirements", "Partially Confirmed", "Core functionality mentioned, but operational details (e.g., payments/accounts/contact flow) need confirmation.")
    else:
        func_c = criterion("functional", "Functional requirements", "Missing", "Key features, user flows, or integrations are not yet listed.")

    # 4. Design preferences
    styles = detected_context.get("design_styles") or []
    has_style_text = bool(styles) or "design" in confirmed_cats or "colour" in confirmed_cats or "color" in confirmed_cats or "font" in confirmed_cats
    has_specific_hex_or_font = bool(re.search(r"#[0-9a-fA-F]{3,6}\b|\b(inter|roboto|poppins|montserrat|lato|jakarta|playfair|serif|sans-serif)\b", text, re.IGNORECASE))
    if has_specific_hex_or_font:
        design_c = criterion("design", "Design preferences", "Confirmed", "Specific colour/font or visual tokens were provided.")
    elif has_style_text:
        design_c = criterion("design", "Design preferences", "Partially Confirmed", "General style adjectives stated, without specific palette, typography, or references.")
    else:
        design_c = criterion("design", "Design preferences", "Missing", "No visual direction, colours, fonts, or reference websites provided.")

    # 5. Content
    content_confirmed = bool(re.search(r"\b(i\s+have\s+(?:my\s+)?(?:logo|brand(?:ing)?|photos?|images?|copy|content|text)|logo\s+and\s+(?:colors?|branding)\s+(?:are\s+)?ready)\b", text, re.IGNORECASE))
    content_missing_or_tbd = bool(re.search(r"\b(don['’]?t\s+have\s+(?:a\s+)?(?:logo|photos?|images?|content|copy|branding)|need\s+(?:a\s+)?(?:logo|copywriting|content|photos?))\b", text, re.IGNORECASE))
    if content_confirmed:
        content_c = criterion("content", "Content & assets", "Confirmed", "Client confirmed existing brand/content assets.")
    elif content_missing_or_tbd or "content" in confirmed_cats:
        content_c = criterion("content", "Content & assets", "To Be Discussed", "Content readiness was flagged as needing discussion or external creation.")
    else:
        content_c = criterion("content", "Content & assets", "Missing", "Ownership of copy, logos, photography, and legal pages is unspecified.")

    # 6. Budget
    budget = str(detected_context.get("budget") or "")
    if budget and "to be confirmed" not in budget.lower():
        budget_c = criterion("budget", "Budget expectations", "Confirmed", f"Budget stated: {budget}.")
    elif re.search(r"\b(haven['’]?t\s+decided|undecided|flexible|open)\b", text, re.IGNORECASE) and "budget" in text.lower():
        budget_c = criterion("budget", "Budget expectations", "To Be Discussed", "Budget explicitly marked undecided/open by client.")
    else:
        budget_c = criterion("budget", "Budget expectations", "Missing", "No budget range or spending ceiling provided.")

    # 7. Delivery expectations
    timeline = str(detected_context.get("timeline") or "")
    if timeline and "to be confirmed" not in timeline.lower():
        delivery_c = criterion("delivery", "Delivery expectations", "Confirmed", f"Timeline stated: {timeline}.")
    elif re.search(r"\b(flexible|no\s+strict|undecided|not\s+sure)\b", text, re.IGNORECASE) and any(k in text.lower() for k in ("deadline", "timeline", "launch")):
        delivery_c = criterion("delivery", "Delivery expectations", "To Be Discussed", "Launch timeline explicitly left open.")
    else:
        delivery_c = criterion("delivery", "Delivery expectations", "Missing", "No launch date or expected delivery timeframe specified.")

    criteria = [purpose, pages_c, func_c, design_c, content_c, budget_c, delivery_c]
    earned = sum(item["points"] for item in criteria)
    max_total = float(len(criteria))
    score = round((earned / max_total) * 100.0, 1)

    if score >= 85:
        overall_status = "Confirmed"
    elif score >= 45:
        overall_status = "Partially Confirmed"
    elif score > 0:
        overall_status = "To Be Discussed"
    else:
        overall_status = "Missing"

    counts = {
        "Confirmed": sum(1 for c in criteria if c["status"] == "Confirmed"),
        "Partially Confirmed": sum(1 for c in criteria if c["status"] == "Partially Confirmed"),
        "To Be Discussed": sum(1 for c in criteria if c["status"] == "To Be Discussed"),
        "Missing": sum(1 for c in criteria if c["status"] == "Missing"),
    }

    return {
        "score": score,
        "earned_points": earned,
        "max_points": max_total,
        "overall_status": overall_status,
        "counts": counts,
        "criteria": criteria,
        "formula": (
            "Each of the 7 criteria earns 1.0 point when Confirmed, 0.5 when Partially Confirmed, "
            "and 0.0 when Missing or To Be Discussed. Readiness % = (Earned Points / 7) × 100."
        ),
        "disclaimer": (
            "This indicator measures requirement completeness based on explicit text provided. "
            "It does not guarantee project quality, delivery success, or quotation accuracy."
        ),
    }
