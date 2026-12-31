"""Modular AI requirement clarification service for BriefReady.

Stage 2 implements a deterministic, local rule-based requirement clarification
engine so the workflow works reliably without pretending an external LLM is
connected. The module preserves a clean provider interface for future live AI
integration (OpenAI, Gemini, Anthropic) via server-side environment variables.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from flask import current_app


SUPPORTED_PROVIDERS = ("openai", "gemini", "anthropic")
MAX_REQUEST_LENGTH = 5000
MIN_INFORMATIVE_WORDS = 6
MIN_INFORMATIVE_CHARS = 25
TO_BE_CONFIRMED = "To be confirmed"


class AIServiceError(RuntimeError):
    """Base exception for AI service errors."""


class AIConfigurationError(AIServiceError):
    """Raised when an external AI provider call is requested without config."""


@dataclass(frozen=True)
class AIProviderConfig:
    """Normalized AI configuration loaded from Flask app config."""

    provider: str
    api_key: str
    model: str
    timeout_seconds: int

    @property
    def is_configured(self) -> bool:
        return bool(self.provider in SUPPORTED_PROVIDERS and self.api_key)


def load_ai_config() -> AIProviderConfig:
    """Read AI configuration values from the active Flask application."""
    return AIProviderConfig(
        provider=str(current_app.config.get("AI_PROVIDER") or "").strip().lower(),
        api_key=str(current_app.config.get("AI_API_KEY") or "").strip(),
        model=str(current_app.config.get("AI_MODEL") or "").strip(),
        timeout_seconds=int(current_app.config.get("AI_TIMEOUT_SECONDS") or 30),
    )


def get_ai_service_status() -> dict[str, Any]:
    """Return honest runtime status of the AI requirement clarification module."""
    cfg = load_ai_config()
    if cfg.is_configured:
        return {
            "configured": True,
            "llm_connected": False,
            "engine": "rule_based_local",
            "mode": "configured_pending_adapter",
            "provider": cfg.provider,
            "model": cfg.model or None,
            "supported_providers": list(SUPPORTED_PROVIDERS),
            "message": (
                f"Credentials detected for '{cfg.provider}', but live LLM adapter calls "
                "are not enabled yet. Local rule-based clarification is active."
            ),
        }

    if cfg.provider and cfg.provider not in SUPPORTED_PROVIDERS:
        reason = (
            f"Unsupported AI_PROVIDER '{cfg.provider}'. Local rule-based analysis is active. "
            f"Supported future providers: {', '.join(SUPPORTED_PROVIDERS)}."
        )
        mode = "local_rule_based_invalid_provider"
    elif cfg.provider and not cfg.api_key:
        reason = (
            f"AI_PROVIDER is set to '{cfg.provider}' without AI_API_KEY. "
            "No external LLM is connected; local rule-based analysis is active."
        )
        mode = "local_rule_based_missing_key"
    else:
        reason = (
            "No external LLM API is configured. BriefReady is using the local "
            "rule-based requirement clarification engine."
        )
        mode = "local_rule_based"

    return {
        "configured": False,
        "llm_connected": False,
        "engine": "rule_based_local",
        "mode": mode,
        "provider": cfg.provider or None,
        "model": cfg.model or None,
        "supported_providers": list(SUPPORTED_PROVIDERS),
        "message": reason,
    }


# ---------------------------------------------------------------------------
# Rule-based extraction dictionaries (strictly grounded in user text)
# ---------------------------------------------------------------------------

BUSINESS_TYPE_PATTERNS: list[tuple[str, str]] = [
    ("Clothing / Apparel", r"\b(clothing|apparel|fashion|boutique|garment|streetwear|wear|dress(?:es)?|t-?shirts?|shoes?|footwear)\b"),
    ("Restaurant / Food & Cafe", r"\b(restaurant|cafe|coffee shop|bakery|catering|food business|bistro|pizza|dining)\b"),
    ("Healthcare / Clinic", r"\b(clinic|dental|dentist|doctor|medical|healthcare|hospital|therapy|wellness center)\b"),
    ("Portfolio / Personal Brand", r"\b(portfolio|personal website|personal brand|photographer|photography|videographer|artist|resume site|cv site)\b"),
    ("Agency / Creative Studio", r"\b(agency|studio|consulting|consultancy|marketing firm|design firm|architecture firm)\b"),
    ("Real Estate", r"\b(real estate|property|realtor|brokerage|apartments?|housing)\b"),
    ("Education / Coaching", r"\b(school|academy|coaching|tutoring|online course|edtech|training center|institute)\b"),
    ("Salon / Beauty & Spa", r"\b(salon|spa|barber|beauty|skincare|cosmetics|makeup)\b"),
    ("Fitness / Gym", r"\b(gym|fitness|personal trainer|yoga|pilates|crossfit)\b"),
    ("SaaS / Tech Startup", r"\b(saas|software|tech startup|web app|mobile app startup|b2b platform)\b"),
    ("Jewelry / Accessories", r"\b(jewelry|jewellery|watches?|accessories|handmade goods)\b"),
    ("Legal / Finance", r"\b(law firm|lawyer|attorney|accounting|accountant|tax firm|financial advisor)\b"),
    ("Travel / Hospitality", r"\b(hotel|resort|travel agency|tour(?:s)?|hospitality|homestay)\b"),
    ("Event / Wedding", r"\b(event management|wedding|planner|conference|venue)\b"),
    ("Nonprofit / Community", r"\b(nonprofit|charity|ngo|foundation|community organization)\b"),
]

DESIGN_STYLE_PATTERNS: list[tuple[str, str]] = [
    ("Modern", r"\bmodern\b"),
    ("Minimalist", r"\b(minimal|minimalist|clean|simple design)\b"),
    ("Luxury / Premium", r"\b(luxury|premium|high[- ]end|elegant|upscale)\b"),
    ("Bold / Vibrant", r"\b(bold|vibrant|colorful|colourful|playful)\b"),
    ("Professional / Corporate", r"\b(professional|corporate|trustworthy|formal)\b"),
    ("Dark theme", r"\b(dark mode|dark theme|dark design)\b"),
    ("Light theme", r"\b(light mode|light theme|bright design)\b"),
    ("Mobile-first / Responsive", r"\b(mobile[- ]first|mobile friendly|responsive)\b"),
]

PAGE_PATTERNS: list[tuple[str, str]] = [
    ("Home page", r"\bhome(?:\s+page)?\b"),
    ("About page", r"\babout(?:\s+us)?(?:\s+page)?\b"),
    ("Contact page", r"\bcontact(?:\s+us)?(?:\s+page)?\b"),
    ("Products / Catalog page", r"\b(products?\s+page|catalog(?:ue)?\s+page|shop\s+page|store\s+page)\b"),
    ("Services page", r"\bservices?(?:\s+page)?\b"),
    ("Pricing page", r"\bpricing(?:\s+page)?\b"),
    ("Blog / Articles page", r"\b(blog|articles?|news\s+section)\b"),
    ("FAQ page", r"\bfaq(?:s)?\b"),
    ("Portfolio / Gallery page", r"\b(gallery|portfolio\s+page|lookbook|case studies?)\b"),
    ("Landing page", r"\blanding\s+page\b"),
    ("Privacy / Policy pages", r"\b(privacy policy|terms(?: and conditions)?|refund policy|shipping policy)\b"),
]

FEATURE_PATTERNS: list[tuple[str, str, str | None]] = [
    (
        "Product browsing / catalog",
        r"\b(browse\s+products?|view\s+products?|product\s+catalog(?:ue)?|show(?:case)?\s+products?|display\s+products?|browse\s+items?)\b",
        "clarify_catalog_vs_ecommerce",
    ),
    (
        "Customer contact option",
        r"\b(contact\s+me|contact\s+us|get\s+in\s+touch|inquir(?:y|ies)|contact\s+form|reach\s+out)\b",
        "clarify_contact_method",
    ),
    (
        "Online purchasing / checkout",
        r"\b(buy\s+online|checkout|shopping\s+cart|add\s+to\s+cart|e-?commerce|online\s+store|sell\s+online|accept\s+orders?)\b",
        "clarify_ecommerce_ops",
    ),
    (
        "Appointment / booking",
        r"\b(book(?:ing)?|appointments?|reserv(?:e|ation)|schedule\s+(?:a\s+)?call)\b",
        "clarify_booking_rules",
    ),
    (
        "User accounts / login",
        r"\b(user\s+accounts?|sign\s*up|log\s*in|customer\s+login|member(?:ship)?\s+area|dashboard)\b",
        "clarify_auth_scope",
    ),
    (
        "Search and filtering",
        r"\b(search\s+bar|search\s+products?|filter(?:s|ing)?|sort(?:ing)?)\b",
        None,
    ),
    (
        "Newsletter / email capture",
        r"\b(newsletter|mailing\s+list|email\s+signup|subscribe)\b",
        None,
    ),
    (
        "Reviews / testimonials",
        r"\b(reviews?|testimonials?|ratings?)\b",
        None,
    ),
    (
        "Admin panel / CMS editing",
        r"\b(admin\s+panel|cms|edit\s+content|update\s+products?|manage\s+inventory)\b",
        None,
    ),
    (
        "Multi-language support",
        r"\b(multi-?language|multilingual|multiple\s+languages?|bilingual)\b",
        None,
    ),
]

INTEGRATION_PATTERNS: list[tuple[str, str]] = [
    ("Stripe", r"\bstripe\b"),
    ("PayPal", r"\bpaypal\b"),
    ("Razorpay", r"\brazorpay\b"),
    ("Shopify", r"\bshopify\b"),
    ("WordPress", r"\bwordpress\b"),
    ("WhatsApp", r"\bwhatsapp\b"),
    ("Instagram", r"\binstagram\b"),
    ("Facebook", r"\bfacebook\b"),
    ("Google Maps", r"\bgoogle\s+maps?\b"),
    ("Google Analytics", r"\bgoogle\s+analytics|ga4\b"),
    ("Calendly", r"\bcalendly\b"),
    ("Mailchimp", r"\bmailchimp\b"),
    ("HubSpot", r"\bhubspot\b"),
    ("Email notifications", r"\bemail\s+notifications?\b"),
    ("Social media links/feeds", r"\bsocial\s+media\b"),
]

UNDECIDED_BUDGET_RE = re.compile(
    r"\b("
    r"(?:haven['’]?t|have\s+not|didn['’]?t|did\s+not|not)\s+(?:decided|set|figured\s+out|chosen)\s+(?:my|the|a)?\s*(?:budget|price|pricing|cost)"
    r"|(?:don['’]?t|do\s+not)\s+know\s+(?:my|the|a)?\s*(?:budget|cost)"
    r"|no\s+(?:set\s+|fixed\s+)?budget"
    r"|budget\s+(?:is\s+)?(?:not\s+decided|undecided|tbd|to\s+be\s+confirmed|unsure|flexible|open)"
    r"|not\s+sure\s+about\s+(?:my|the)?\s*budget"
    r")\b",
    re.IGNORECASE,
)

UNDECIDED_PAGES_RE = re.compile(
    r"\b("
    r"(?:haven['’]?t|have\s+not|not)\s+decided\b[^.?!]{0,45}\b(?:how\s+many\s+pages|pages?|sitemap)"
    r"|(?:don['’]?t|do\s+not)\s+know\b[^.?!]{0,35}\b(?:how\s+many\s+pages|pages?)"
    r"|not\s+sure\b[^.?!]{0,35}\b(?:how\s+many\s+pages|pages?)"
    r"|how\s+many\s+pages\s+i\s+need"
    r")\b",
    re.IGNORECASE,
)

UNDECIDED_TIMELINE_RE = re.compile(
    r"\b("
    r"(?:haven['’]?t|have\s+not|not)\s+decided\b[^.?!]{0,35}\b(?:timeline|deadline|launch\s+date)"
    r"|no\s+(?:strict\s+|fixed\s+|hard\s+)?deadline"
    r"|timeline\s+(?:is\s+)?(?:undecided|tbd|flexible|not\s+sure)"
    r"|not\s+sure\s+(?:when|about\s+(?:the\s+)?timeline)"
    r")\b",
    re.IGNORECASE,
)

BUDGET_VALUE_RE = re.compile(
    r"(?:"
    r"(?:[$₹€£]|usd|inr|eur|gbp)\s*\d[\d,]*(?:\.\d{1,2})?\s*k?"
    r"|\b\d[\d,]*(?:\.\d{1,2})?\s*(?:usd|dollars?|inr|rupees?|eur|euros?|gbp|pounds?)\b"
    r"|\bbudget\s+(?:is|of|around|under|up\s+to|~)?\s*(?:[$₹€£])?\s*\d[\d,]*(?:\.\d{1,2})?\s*k?\b"
    r")",
    re.IGNORECASE,
)

TIMELINE_VALUE_RE = re.compile(
    r"\b("
    r"(?:within|in|by|around|next)\s+\d+\s*(?:days?|weeks?|months?)"
    r"|by\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)(?:\s+\d{1,2})?(?:,?\s*\d{4})?"
    r"|asap|as\s+soon\s+as\s+possible|urgent(?:ly)?|this\s+(?:week|month)|next\s+(?:week|month)"
    r")\b",
    re.IGNORECASE,
)

PAGE_COUNT_RE = re.compile(
    r"\b(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\s*[- ]?\s*pages?\b",
    re.IGNORECASE,
)

CONTENT_READY_RE = re.compile(
    r"\b(i\s+have\s+(?:my\s+)?(?:logo|brand(?:ing)?|photos?|images?|copy|content|text)|logo\s+(?:and\s+)?(?:colors?|branding)\s+(?:are\s+)?ready)\b",
    re.IGNORECASE,
)

CONTENT_MISSING_RE = re.compile(
    r"\b((?:don['’]?t|do\s+not)\s+have\s+(?:a\s+)?(?:logo|photos?|images?|content|copy|branding)|need\s+(?:a\s+)?(?:logo|copywriting|content\s+writing|photos?))\b",
    re.IGNORECASE,
)

AUDIENCE_RE = re.compile(
    r"\b(?:for|targeting|aimed\s+at)\s+((?:young\s+adults?|teens?|women|men|kids|families|local\s+customers?|small\s+businesses?|startups?|b2b\s+clients?|students?|professionals?|seniors?))\b",
    re.IGNORECASE,
)


def _find_match_phrase(text: str, pattern: str) -> str | None:
    match = re.search(pattern, text, flags=re.IGNORECASE)
    return match.group(0).strip() if match else None


def _add_unique_question(
    questions: list[dict[str, str]],
    seen: set[str],
    category: str,
    question: str,
    why_it_matters: str,
) -> None:
    key = question.strip().lower()
    if key not in seen:
        seen.add(key)
        questions.append(
            {
                "category": category,
                "question": question,
                "why_it_matters": why_it_matters,
            }
        )


def _build_structured_brief_text(
    original_request: str,
    input_quality: dict[str, Any],
    confirmed: list[dict[str, str]],
    unclear: list[dict[str, str]],
    missing: list[dict[str, str]],
    deliverables: list[dict[str, str]],
    questions: list[dict[str, str]],
    detected_context: dict[str, Any],
) -> str:
    """Format a clean, freelancer-ready plain-text brief that clients can edit."""
    lines: list[str] = [
        "BRIEFREADY PROJECT BRIEF (DRAFT)",
        "=" * 34,
        "Analysis engine: Local rule-based engine (no external LLM connected)",
        "",
        "1. Original Client Request",
        f'"{original_request}"',
        "",
        "2. Project Snapshot",
        f"- Business type: {detected_context['business_type']}",
        f"- Design preference: {detected_context['design_style']}",
        f"- Pages / sitemap: {detected_context['pages_summary']}",
        f"- Budget: {detected_context['budget']}",
        f"- Timeline: {detected_context['timeline']}",
        f"- Target audience: {detected_context['audience']}",
        f"- Integrations: {detected_context['integrations_summary']}",
        f"- Content & brand assets: {detected_context['content_readiness']}",
        "",
    ]

    if input_quality["status"] == "too_brief":
        lines.append("NOTE: The original request is very brief. Add the missing details below before requesting quotes.")
        lines.append("")

    lines.append("3. Confirmed Requirements (Explicitly Stated)")
    if confirmed:
        for item in confirmed:
            lines.append(f"- [{item['category']}] {item['detail']} (from: \"{item['source_phrase']}\")")
    else:
        lines.append(f"- {TO_BE_CONFIRMED} — no specific requirements were explicitly stated yet.")
    lines.append("")

    lines.append("4. Unclear Requirements (Need Clarification)")
    if unclear:
        for item in unclear:
            lines.append(f"- {item['topic']}: {item['issue']} [Status: {item['current_status']}]")
    else:
        lines.append("- None flagged in the provided wording, pending full scope confirmation.")
    lines.append("")

    lines.append("5. Missing Decisions (To Be Confirmed)")
    for item in missing:
        lines.append(f"- {item['item']}: {item['status']} — {item['reason']}")
    lines.append("")

    lines.append("6. Deliverables Checklist")
    for item in deliverables:
        lines.append(f"- [ ] {item['item']} — {item['status']} ({item['basis']})")
    lines.append("")

    lines.append("7. Questions to Confirm Before Quoting")
    for idx, q in enumerate(questions, start=1):
        lines.append(f"{idx}. [{q['category']}] {q['question']}")

    return "\n".join(lines)


def _analyze_with_local_rules(
    raw_idea: str,
    design_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Perform strict, non-hallucinating rule-based requirement clarification."""
    text = raw_idea  # Preserved verbatim for Original Request section.
    words = re.findall(r"[A-Za-z0-9]+(?:['’\-][A-Za-z0-9]+)*", text)
    word_count = len(words)
    char_count = len(text.strip())
    is_too_brief = word_count < MIN_INFORMATIVE_WORDS or char_count < MIN_INFORMATIVE_CHARS

    guidance: list[str] = []
    if is_too_brief:
        guidance = [
            "Describe your business or website purpose (e.g., clothing store, clinic, portfolio).",
            "List the key actions visitors should take (e.g., browse products, book a call, submit a form).",
            "Mention pages you know you need, or state if the page list is undecided.",
            "Share visual/style preferences, integrations, budget range, and desired launch timeline (if known).",
        ]

    confirmed: list[dict[str, str]] = []
    unclear: list[dict[str, str]] = []
    missing: list[dict[str, str]] = []
    deliverables: list[dict[str, str]] = []
    questions: list[dict[str, str]] = []
    seen_questions: set[str] = set()

    # Track detected context safely with TO_BE_CONFIRMED defaults.
    business_types: list[str] = []
    design_styles: list[str] = []
    pages_mentioned: list[str] = []
    features_mentioned: list[str] = []
    integrations_mentioned: list[str] = []
    feature_flags: set[str] = set()

    if design_context and design_context.get("title"):
        confirmed.append(
            {
                "category": "Selected Design",
                "detail": f"Reference design selected: {design_context['title']}",
                "source_phrase": str(design_context["title"]),
            }
        )

    # 1. Business type
    for label, pattern in BUSINESS_TYPE_PATTERNS:
        phrase = _find_match_phrase(text, pattern)
        if phrase:
            business_types.append(label)
            confirmed.append(
                {
                    "category": "Business Type",
                    "detail": label,
                    "source_phrase": phrase,
                }
            )

    # 2. Design style preferences
    for label, pattern in DESIGN_STYLE_PATTERNS:
        phrase = _find_match_phrase(text, pattern)
        if phrase:
            design_styles.append(label)
            confirmed.append(
                {
                    "category": "Design Preference",
                    "detail": f"{label} look/feel requested",
                    "source_phrase": phrase,
                }
            )
            if label == "Modern":
                unclear.append(
                    {
                        "topic": 'Visual direction ("modern")',
                        "issue": (
                            '"Modern" is subjective. Brand colors, typography, layout density, '
                            "and 2–3 reference websites have not been specified."
                        ),
                        "current_status": TO_BE_CONFIRMED,
                    }
                )
                _add_unique_question(
                    questions,
                    seen_questions,
                    "Design Style",
                    'What does "modern" look like for your brand—do you have brand colors, fonts, or 2–3 example websites you like?',
                    "Avoids subjective design revisions once mockups start.",
                )

    # 3. Pages mentioned vs explicitly undecided
    pages_undecided_match = UNDECIDED_PAGES_RE.search(text)
    page_count_match = PAGE_COUNT_RE.search(text)

    if pages_undecided_match:
        unclear.append(
            {
                "topic": "Page count & sitemap",
                "issue": "The client explicitly has not decided how many pages or which sections are needed.",
                "current_status": TO_BE_CONFIRMED,
            }
        )
        missing.append(
            {
                "item": "Page count & sitemap",
                "status": TO_BE_CONFIRMED,
                "reason": f'Marked undecided in request ("{pages_undecided_match.group(0).strip()}").',
            }
        )
        _add_unique_question(
            questions,
            seen_questions,
            "Pages & Sitemap",
            "Which core pages should be included at launch (for example: Home, Products/Catalog, About, Contact, or FAQ)?",
            "Total page count directly drives design effort, build time, and quotation price.",
        )
    else:
        for label, pattern in PAGE_PATTERNS:
            phrase = _find_match_phrase(text, pattern)
            if phrase:
                pages_mentioned.append(label)
                confirmed.append(
                    {
                        "category": "Page",
                        "detail": label,
                        "source_phrase": phrase,
                    }
                )
        if page_count_match and not re.search(r"how\s+many\s+pages", text, re.IGNORECASE):
            phrase = page_count_match.group(0).strip()
            pages_mentioned.append(phrase)
            confirmed.append(
                {
                    "category": "Page Count",
                    "detail": f"Requested scope mentions {phrase}",
                    "source_phrase": phrase,
                }
            )

        if not pages_mentioned:
            missing.append(
                {
                    "item": "Page count & sitemap",
                    "status": TO_BE_CONFIRMED,
                    "reason": "No specific pages or page count were stated in the request.",
                }
            )
            _add_unique_question(
                questions,
                seen_questions,
                "Pages & Sitemap",
                "How many pages do you expect, and which sections must be included for launch?",
                "Defines the exact scope freelancers are quoting on.",
            )

    # 4. Features mentioned
    for label, pattern, flag in FEATURE_PATTERNS:
        phrase = _find_match_phrase(text, pattern)
        if phrase:
            features_mentioned.append(label)
            confirmed.append(
                {
                    "category": "Feature",
                    "detail": label,
                    "source_phrase": phrase,
                }
            )
            if flag:
                feature_flags.add(flag)

    if "clarify_catalog_vs_ecommerce" in feature_flags and "clarify_ecommerce_ops" not in feature_flags:
        unclear.append(
            {
                "topic": "Product browsing vs. online checkout",
                "issue": (
                    "The request asks for customers to browse products, but does not state whether "
                    "this is a showcase catalog only or a full store with cart, checkout, and payments."
                ),
                "current_status": TO_BE_CONFIRMED,
            }
        )
        missing.append(
            {
                "item": "Catalog vs. full e-commerce scope",
                "status": TO_BE_CONFIRMED,
                "reason": "Browsing was requested, but shopping cart, checkout, and payment processing were not mentioned.",
            }
        )
        _add_unique_question(
            questions,
            seen_questions,
            "E-Commerce Scope",
            "Should customers only browse products and reach out to order, or do you also need a shopping cart, checkout, and online payments?",
            "Full e-commerce significantly changes architecture, integrations, security, and cost.",
        )
        _add_unique_question(
            questions,
            seen_questions,
            "Product Catalog",
            "Roughly how many products will you list, and do they need categories, search, filters, or variants (such as size and color)?",
            "Determines database/CMS structure and product entry effort.",
        )

    if "clarify_ecommerce_ops" in feature_flags:
        missing.append(
            {
                "item": "Payment, shipping & tax setup",
                "status": TO_BE_CONFIRMED,
                "reason": "Online selling was mentioned, but preferred payment gateway, shipping rules, and taxes were not specified.",
            }
        )
        _add_unique_question(
            questions,
            seen_questions,
            "Payments & Shipping",
            "Which payment gateway(s) and shipping/delivery rules should the store support?",
            "Required before estimating checkout and compliance work.",
        )

    if "clarify_contact_method" in feature_flags:
        unclear.append(
            {
                "topic": "Customer contact workflow",
                "issue": (
                    "The request says customers should be able to contact the business, but does not "
                    "specify the channel (contact form, email link, phone, WhatsApp, chat, or map/address)."
                ),
                "current_status": TO_BE_CONFIRMED,
            }
        )
        _add_unique_question(
            questions,
            seen_questions,
            "Contact Workflow",
            "How should customers contact you (for example: an inquiry form with email alerts, WhatsApp link, phone number, or store address/map)?",
            "Ensures the right contact integration and spam protection are included.",
        )

    if "clarify_booking_rules" in feature_flags:
        unclear.append(
            {
                "topic": "Booking rules & calendar sync",
                "issue": "Appointment/booking was requested, but duration, availability rules, reminders, and calendar sync are unspecified.",
                "current_status": TO_BE_CONFIRMED,
            }
        )
        _add_unique_question(
            questions,
            seen_questions,
            "Booking Logic",
            "Should bookings sync with an external calendar or accept deposits, and do you need automated reminders?",
            "Clarifies whether a third-party widget or custom scheduling backend is needed.",
        )

    if "clarify_auth_scope" in feature_flags:
        unclear.append(
            {
                "topic": "User account capabilities",
                "issue": "Accounts/login were mentioned, but user roles, permissions, and account features are not detailed.",
                "current_status": TO_BE_CONFIRMED,
            }
        )
        _add_unique_question(
            questions,
            seen_questions,
            "Accounts & Roles",
            "What actions should signed-in users be able to perform inside their accounts?",
            "Defines authentication, authorization, and profile data scope.",
        )

    if not features_mentioned:
        missing.append(
            {
                "item": "Core features & user actions",
                "status": TO_BE_CONFIRMED,
                "reason": "No specific functional features were described in the request.",
            }
        )
        _add_unique_question(
            questions,
            seen_questions,
            "Features",
            "What are the top 2–4 actions visitors should be able to complete on the website?",
            "Core functionality shapes both backend complexity and deliverables.",
        )

    # 5. Integrations
    for label, pattern in INTEGRATION_PATTERNS:
        phrase = _find_match_phrase(text, pattern)
        if phrase:
            integrations_mentioned.append(label)
            confirmed.append(
                {
                    "category": "Integration",
                    "detail": label,
                    "source_phrase": phrase,
                }
            )

    if not integrations_mentioned:
        missing.append(
            {
                "item": "Third-party integrations",
                "status": TO_BE_CONFIRMED,
                "reason": "No payment, messaging, analytics, social, or CRM integrations were specified.",
            }
        )
        _add_unique_question(
            questions,
            seen_questions,
            "Integrations",
            "Do you need any third-party tools connected (such as Instagram, WhatsApp, Google Maps, analytics, or a payment provider)?",
            "Integrations can introduce API accounts, fees, and extra setup time.",
        )

    # 6. Budget (negation-aware so "haven't decided my budget" is never misread)
    budget_undecided_match = UNDECIDED_BUDGET_RE.search(text)
    budget_value_match = None if budget_undecided_match else BUDGET_VALUE_RE.search(text)

    if budget_undecided_match:
        budget_status = TO_BE_CONFIRMED
        missing.append(
            {
                "item": "Budget range",
                "status": TO_BE_CONFIRMED,
                "reason": f'Marked undecided in request ("{budget_undecided_match.group(0).strip()}").',
            }
        )
        _add_unique_question(
            questions,
            seen_questions,
            "Budget",
            "Do you have an approximate budget range in mind to help freelancers propose the right scope (MVP vs. full-featured)?",
            "Helps match expectations and prevent over- or under-scoped proposals.",
        )
    elif budget_value_match:
        budget_status = budget_value_match.group(0).strip().rstrip(",.;:")
        confirmed.append(
            {
                "category": "Budget",
                "detail": f"Mentioned budget: {budget_status}",
                "source_phrase": budget_status,
            }
        )
    else:
        budget_status = TO_BE_CONFIRMED
        missing.append(
            {
                "item": "Budget range",
                "status": TO_BE_CONFIRMED,
                "reason": "No budget or target price range was provided.",
            }
        )
        _add_unique_question(
            questions,
            seen_questions,
            "Budget",
            "What approximate budget range are you planning for this project?",
            "Ensures quotes and recommended approaches fit your target investment.",
        )

    # 7. Timeline (negation-aware)
    timeline_undecided_match = UNDECIDED_TIMELINE_RE.search(text)
    timeline_value_match = None if timeline_undecided_match else TIMELINE_VALUE_RE.search(text)

    if timeline_undecided_match:
        timeline_status = TO_BE_CONFIRMED
        missing.append(
            {
                "item": "Timeline & launch date",
                "status": TO_BE_CONFIRMED,
                "reason": f'Marked undecided in request ("{timeline_undecided_match.group(0).strip()}").',
            }
        )
        _add_unique_question(
            questions,
            seen_questions,
            "Timeline",
            "Is there a target launch date or milestone you are aiming for?",
            "Determines sprint pace and freelancer availability requirements.",
        )
    elif timeline_value_match:
        timeline_status = timeline_value_match.group(0).strip().rstrip(",.;:")
        confirmed.append(
            {
                "category": "Timeline",
                "detail": f"Mentioned timeline: {timeline_status}",
                "source_phrase": timeline_status,
            }
        )
    else:
        timeline_status = TO_BE_CONFIRMED
        missing.append(
            {
                "item": "Timeline & launch date",
                "status": TO_BE_CONFIRMED,
                "reason": "No desired launch date or delivery window was mentioned.",
            }
        )
        _add_unique_question(
            questions,
            seen_questions,
            "Timeline",
            "When would you like the website to launch, and are there any hard deadlines?",
            "Lets freelancers confirm availability and realistic delivery milestones.",
        )

    # 8. Target audience
    audience_match = AUDIENCE_RE.search(text)
    if audience_match:
        audience_status = audience_match.group(1).strip()
        confirmed.append(
            {
                "category": "Target Audience",
                "detail": audience_status,
                "source_phrase": audience_match.group(0).strip(),
            }
        )
    else:
        audience_status = TO_BE_CONFIRMED
        missing.append(
            {
                "item": "Target audience & region",
                "status": TO_BE_CONFIRMED,
                "reason": "Who the website serves and their location/currency were not specified.",
            }
        )
        _add_unique_question(
            questions,
            seen_questions,
            "Audience",
            "Who are your primary customers, and which regions/currencies should the site focus on?",
            "Guides messaging, visual tone, mobile priority, and localization.",
        )

    # 9. Content, branding & photography readiness
    content_ready_match = CONTENT_READY_RE.search(text)
    content_missing_match = CONTENT_MISSING_RE.search(text)

    if content_ready_match:
        content_status = f"Partially/fully available (stated: \"{content_ready_match.group(0).strip()}\")"
        confirmed.append(
            {
                "category": "Content & Assets",
                "detail": "Client mentioned existing brand or content assets",
                "source_phrase": content_ready_match.group(0).strip(),
            }
        )
    elif content_missing_match:
        content_status = "Needs creation — To be confirmed"
        missing.append(
            {
                "item": "Logo, copy & photography scope",
                "status": TO_BE_CONFIRMED,
                "reason": f'Client indicated missing assets ("{content_missing_match.group(0).strip()}").',
            }
        )
        _add_unique_question(
            questions,
            seen_questions,
            "Content & Branding",
            "Should the freelancer provide branding/copywriting/photo sourcing, or will you supply final assets later?",
            "Content creation is separate from web development and affects pricing.",
        )
    else:
        content_status = TO_BE_CONFIRMED
        missing.append(
            {
                "item": "Content, branding & photography readiness",
                "status": TO_BE_CONFIRMED,
                "reason": "Not stated whether logo, brand guidelines, written copy, and images are ready.",
            }
        )
        _add_unique_question(
            questions,
            seen_questions,
            "Content & Branding",
            "Do you already have your logo, brand guidelines, written copy, and product/business photos ready?",
            "Missing content is the #1 cause of website project delays.",
        )

    # 10. Hosting, domain & self-management (CMS)
    if not re.search(r"\b(hosting|domain|cms|wordpress|shopify|webflow|self-manage|edit\s+myself|update\s+products?)\b", text, re.IGNORECASE):
        missing.append(
            {
                "item": "Domain, hosting & content management (CMS)",
                "status": TO_BE_CONFIRMED,
                "reason": "No preference stated for domain ownership, hosting, or updating content independently.",
            }
        )
        _add_unique_question(
            questions,
            seen_questions,
            "Platform & Updates",
            "Do you already own a domain/hosting, and will you need an easy way to add or edit content yourself after launch?",
            "Determines whether a CMS/admin panel or static build is best.",
        )

    # 11. Business type missing
    if not business_types:
        missing.append(
            {
                "item": "Business type / industry",
                "status": TO_BE_CONFIRMED,
                "reason": "No specific industry or business model was detected in the request.",
            }
        )
        _add_unique_question(
            questions,
            seen_questions,
            "Business Context",
            "What type of business, product, or service is this website for?",
            "Shapes layout structure, trust elements, and essential pages.",
        )

    # 12. Deliverables checklist (strictly tied to stated items or marked To be confirmed)
    for item in confirmed:
        if item["category"] == "Feature":
            deliverables.append(
                {
                    "item": item["detail"],
                    "status": "Confirmed (details pending clarification)" if item["detail"] in {
                        "Product browsing / catalog",
                        "Customer contact option",
                        "Online purchasing / checkout",
                        "Appointment / booking",
                        "User accounts / login",
                    } else "Confirmed",
                    "basis": f'Based on stated phrase: "{item["source_phrase"]}"',
                }
            )
        elif item["category"] == "Page":
            deliverables.append(
                {
                    "item": f"Design and build {item['detail']}",
                    "status": "Confirmed",
                    "basis": f'Based on stated phrase: "{item["source_phrase"]}"',
                }
            )
        elif item["category"] == "Integration":
            deliverables.append(
                {
                    "item": f"Integrate {item['detail']}",
                    "status": "Confirmed",
                    "basis": f'Based on stated phrase: "{item["source_phrase"]}"',
                }
            )

    deliverables.extend(
        [
            {
                "item": "Final page list / sitemap & wireframe approval",
                "status": TO_BE_CONFIRMED,
                "basis": "Required once exact pages are confirmed",
            },
            {
                "item": "Visual UI design (brand colors, typography, layout)",
                "status": TO_BE_CONFIRMED,
                "basis": (
                    f'Style cue noted: {", ".join(design_styles)}; specific brand direction pending'
                    if design_styles
                    else "Design direction has not been specified yet"
                ),
            },
            {
                "item": "Responsive desktop, tablet & mobile testing",
                "status": TO_BE_CONFIRMED,
                "basis": "Recommended standard deliverable — confirm in final quote",
            },
            {
                "item": "Deployment, domain connection & launch handoff",
                "status": TO_BE_CONFIRMED,
                "basis": "Hosting and domain setup still to be confirmed",
            },
        ]
    )

    if not business_types:
        business_summary = TO_BE_CONFIRMED
    else:
        business_summary = ", ".join(dict.fromkeys(business_types))

    design_summary = ", ".join(dict.fromkeys(design_styles)) if design_styles else TO_BE_CONFIRMED
    pages_summary = ", ".join(dict.fromkeys(pages_mentioned)) if pages_mentioned else TO_BE_CONFIRMED
    integrations_summary = (
        ", ".join(dict.fromkeys(integrations_mentioned)) if integrations_mentioned else TO_BE_CONFIRMED
    )

    detected_context = {
        "business_type": business_summary,
        "design_style": design_summary,
        "pages_mentioned": list(dict.fromkeys(pages_mentioned)),
        "pages_summary": pages_summary,
        "features_mentioned": list(dict.fromkeys(features_mentioned)),
        "integrations_mentioned": list(dict.fromkeys(integrations_mentioned)),
        "integrations_summary": integrations_summary,
        "budget": budget_status,
        "timeline": timeline_status,
        "audience": audience_status,
        "content_readiness": content_status,
    }

    input_quality = {
        "status": "too_brief" if is_too_brief else "sufficient",
        "word_count": word_count,
        "char_count": char_count,
        "guidance": guidance,
    }

    brief_text = _build_structured_brief_text(
        original_request=text,
        input_quality=input_quality,
        confirmed=confirmed,
        unclear=unclear,
        missing=missing,
        deliverables=deliverables,
        questions=questions,
        detected_context=detected_context,
    )

    status = get_ai_service_status()
    return {
        "engine": "rule_based_local",
        "llm_connected": False,
        "provider_status": status["mode"],
        "analysis_note": (
            "Generated by BriefReady's local rule-based requirement analyzer. "
            "No external LLM API is connected. Unknown details are explicitly marked "
            '"To be confirmed" and are never assumed.'
        ),
        "input_quality": input_quality,
        "detected_context": detected_context,
        "sections": {
            "original_request": text,
            "confirmed_requirements": confirmed,
            "unclear_requirements": unclear,
            "missing_decisions": missing,
            "deliverables_checklist": deliverables,
            "questions_to_ask_client": questions,
            "structured_project_brief": brief_text,
        },
    }


def _call_external_llm_provider(
    raw_idea: str,
    cfg: AIProviderConfig,
    design_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Placeholder hook for future real LLM adapter integration.

    Keep all external provider keys strictly server-side inside Flask config/.env.
    """
    del raw_idea, cfg, design_context
    raise NotImplementedError(
        "External LLM provider adapters are not implemented in Stage 2. "
        "Falling back explicitly to the local rule-based engine."
    )


def clarify_project_requirements(
    raw_idea: str,
    design_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Analyze a client's website idea and return a structured clarification JSON dict.

    Uses the local rule-based analysis engine whenever no live LLM adapter is active.
    Never fabricates requirements or pretends an LLM is connected.
    """
    if not isinstance(raw_idea, str):
        raise ValueError("Project request must be provided as text.")

    if not raw_idea.strip():
        raise ValueError("Please describe your website idea before analyzing requirements.")

    if len(raw_idea) > MAX_REQUEST_LENGTH:
        raise ValueError(
            f"Please keep your project request under {MAX_REQUEST_LENGTH} characters."
        )

    # Note: Even if AI_PROVIDER/AI_API_KEY are set in .env, Stage 2 does not yet
    # call an external LLM. Keep this architecture ready without faking LLM output.
    return _analyze_with_local_rules(raw_idea=raw_idea, design_context=design_context)
