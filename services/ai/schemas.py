"""Strict schemas, constants, and validation helpers for the AI service layer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

SUPPORTED_PROVIDERS = ("openai", "gemini", "anthropic")
MAX_REQUEST_LENGTH = 5000
MIN_INFORMATIVE_WORDS = 6
MIN_INFORMATIVE_CHARS = 25
TO_BE_CONFIRMED = "To be confirmed"

ALLOWED_TOP_LEVEL_KEYS = frozenset(
    {
        "engine",
        "llm_connected",
        "provider_status",
        "analysis_note",
        "input_quality",
        "detected_context",
        "sections",
        "fallback_used",
        "fallback_reason",
        "readiness_indicator",
        "assumptions_requiring_confirmation",
    }
)

REQUIRED_TOP_LEVEL_KEYS = frozenset(
    {
        "engine",
        "llm_connected",
        "provider_status",
        "analysis_note",
        "input_quality",
        "detected_context",
        "sections",
    }
)

REQUIRED_SECTION_KEYS = frozenset(
    {
        "original_request",
        "confirmed_requirements",
        "unclear_requirements",
        "missing_decisions",
        "deliverables_checklist",
        "questions_to_ask_client",
        "structured_project_brief",
    }
)

FORBIDDEN_SECRET_KEYS = frozenset(
    {"api_key", "ai_api_key", "secret_key", "authorization", "token", "password"}
)

REQUIRED_STATUS_KEYS = frozenset(
    {
        "configured",
        "llm_connected",
        "engine",
        "mode",
        "provider",
        "model",
        "supported_providers",
        "message",
    }
)

LIST_SECTION_REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "confirmed_requirements": ("category", "detail", "source_phrase"),
    "unclear_requirements": ("topic", "issue", "current_status"),
    "missing_decisions": ("item", "status", "reason"),
    "deliverables_checklist": ("item", "status", "basis"),
    "questions_to_ask_client": ("category", "question", "why_it_matters"),
}


class AIServiceError(RuntimeError):
    """Base exception for AI service errors."""


class AISchemaValidationError(AIServiceError):
    """Raised when an AI provider returns a response that violates the contract."""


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

    def __repr__(self) -> str:
        # Never leak api_key into logs, tracebacks, or debug representations.
        return (
            f"AIProviderConfig(provider={self.provider!r}, "
            f"api_key_set={bool(self.api_key)}, "
            f"model={self.model!r}, timeout_seconds={self.timeout_seconds!r})"
        )


def _assert_no_secret_keys(obj: Any, path: str = "root") -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            if str(key).lower() in FORBIDDEN_SECRET_KEYS:
                raise AISchemaValidationError(
                    f"Forbidden secret-like key '{key}' found at '{path}'."
                )
            _assert_no_secret_keys(value, f"{path}.{key}")
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _assert_no_secret_keys(item, f"{path}[{idx}]")


def _require_non_empty_str(container: dict[str, Any], key: str, path: str) -> None:
    val = container.get(key)
    if not isinstance(val, str) or not val.strip():
        raise AISchemaValidationError(
            f"Field '{path}.{key}' must be a non-empty string."
        )


def validate_status_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate the JSON payload returned by get_ai_service_status()."""
    if not isinstance(payload, dict):
        raise AISchemaValidationError("Status payload must be a dictionary.")

    _assert_no_secret_keys(payload, "status")

    missing = REQUIRED_STATUS_KEYS - payload.keys()
    if missing:
        raise AISchemaValidationError(
            f"Status payload missing required keys: {sorted(missing)}."
        )

    extra = payload.keys() - REQUIRED_STATUS_KEYS
    if extra:
        raise AISchemaValidationError(
            f"Status payload contains unexpected keys: {sorted(extra)}."
        )

    if not isinstance(payload["configured"], bool):
        raise AISchemaValidationError("'status.configured' must be a boolean.")
    if not isinstance(payload["llm_connected"], bool):
        raise AISchemaValidationError("'status.llm_connected' must be a boolean.")
    if not isinstance(payload["supported_providers"], list) or not all(
        isinstance(item, str) for item in payload["supported_providers"]
    ):
        raise AISchemaValidationError("'status.supported_providers' must be a list of strings.")
    for field in ("engine", "mode", "message"):
        _require_non_empty_str(payload, field, "status")
    for opt_field in ("provider", "model"):
        if payload[opt_field] is not None and not isinstance(payload[opt_field], str):
            raise AISchemaValidationError(f"'status.{opt_field}' must be a string or None.")

    return payload


def validate_analysis_response(
    payload: dict[str, Any],
    *,
    analysis_kind: str = "clarification",
) -> dict[str, Any]:
    """Strictly validate clarification and customization analysis payloads."""
    if not isinstance(payload, dict):
        raise AISchemaValidationError("Analysis response must be a dictionary.")

    _assert_no_secret_keys(payload, "response")

    missing = REQUIRED_TOP_LEVEL_KEYS - payload.keys()
    if missing:
        raise AISchemaValidationError(
            f"Analysis response missing required keys: {sorted(missing)}."
        )

    extra = payload.keys() - ALLOWED_TOP_LEVEL_KEYS
    if extra:
        raise AISchemaValidationError(
            f"Analysis response contains unexpected keys: {sorted(extra)}."
        )

    for str_key in ("engine", "provider_status", "analysis_note"):
        _require_non_empty_str(payload, str_key, "response")

    if not isinstance(payload["llm_connected"], bool):
        raise AISchemaValidationError("'response.llm_connected' must be a boolean.")

    if "fallback_used" in payload and not isinstance(payload["fallback_used"], bool):
        raise AISchemaValidationError("'response.fallback_used' must be a boolean.")

    if "fallback_reason" in payload and payload["fallback_reason"] is not None:
        if not isinstance(payload["fallback_reason"], str):
            raise AISchemaValidationError("'response.fallback_reason' must be a string or None.")

    if "assumptions_requiring_confirmation" in payload:
        assumptions = payload["assumptions_requiring_confirmation"]
        if not isinstance(assumptions, list):
            raise AISchemaValidationError("'response.assumptions_requiring_confirmation' must be a list.")

    if "readiness_indicator" in payload:
        readiness = payload["readiness_indicator"]
        if not isinstance(readiness, dict) or not isinstance(readiness.get("criteria"), list):
            raise AISchemaValidationError("'response.readiness_indicator' must be a dictionary with criteria.")

    quality = payload["input_quality"]
    if not isinstance(quality, dict):
        raise AISchemaValidationError("'response.input_quality' must be a dictionary.")
    if quality.get("status") not in {"too_brief", "sufficient"}:
        raise AISchemaValidationError(
            "'response.input_quality.status' must be 'too_brief' or 'sufficient'."
        )
    for int_key in ("word_count", "char_count"):
        val = quality.get(int_key)
        if not isinstance(val, int) or isinstance(val, bool) or val < 0:
            raise AISchemaValidationError(
                f"'response.input_quality.{int_key}' must be a non-negative integer."
            )
    if not isinstance(quality.get("guidance"), list) or not all(
        isinstance(item, str) for item in quality["guidance"]
    ):
        raise AISchemaValidationError("'response.input_quality.guidance' must be a list of strings.")

    if analysis_kind == "customization":
        filled = quality.get("filled_fields_count")
        if not isinstance(filled, int) or isinstance(filled, bool) or filled < 0:
            raise AISchemaValidationError(
                "'response.input_quality.filled_fields_count' must be a non-negative integer."
            )

    if not isinstance(payload["detected_context"], dict):
        raise AISchemaValidationError("'response.detected_context' must be a dictionary.")

    sections = payload["sections"]
    if not isinstance(sections, dict):
        raise AISchemaValidationError("'response.sections' must be a dictionary.")

    missing_sections = REQUIRED_SECTION_KEYS - sections.keys()
    if missing_sections:
        raise AISchemaValidationError(
            f"'response.sections' missing required keys: {sorted(missing_sections)}."
        )

    extra_sections = sections.keys() - REQUIRED_SECTION_KEYS
    if extra_sections:
        raise AISchemaValidationError(
            f"'response.sections' contains unexpected keys: {sorted(extra_sections)}."
        )

    if not isinstance(sections["original_request"], str):
        raise AISchemaValidationError("'response.sections.original_request' must be a string.")
    if not isinstance(sections["structured_project_brief"], str):
        raise AISchemaValidationError(
            "'response.sections.structured_project_brief' must be a string."
        )

    for section_name, required_fields in LIST_SECTION_REQUIRED_FIELDS.items():
        items = sections[section_name]
        if not isinstance(items, list):
            raise AISchemaValidationError(f"'response.sections.{section_name}' must be a list.")
        for idx, entry in enumerate(items):
            if not isinstance(entry, dict):
                raise AISchemaValidationError(
                    f"'response.sections.{section_name}[{idx}]' must be a dictionary."
                )
            for req_field in required_fields:
                if req_field not in entry or not isinstance(entry[req_field], str):
                    raise AISchemaValidationError(
                        f"'response.sections.{section_name}[{idx}].{req_field}' must be a string."
                    )

    return payload
