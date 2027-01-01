"""Backward-compatible facade for BriefReady's modular AI package (`services.ai`).

All callers can continue importing from `services.ai_service` without change.
The deterministic rule-based engine now lives in `services.ai.providers.local_rules`,
orchestration and fallback logic in `services.ai.orchestrator`, and strict payload
contracts in `services.ai.schemas`. No external LLM API is connected.
"""

from services.ai import (
    AIOrchestrator,
    AIProvider,
    AIProviderConfig,
    AISchemaValidationError,
    AIServiceError,
    CUSTOMIZATION_FIELD_LABELS,
    LocalRulesProvider,
    MAX_REQUEST_LENGTH,
    MIN_INFORMATIVE_CHARS,
    MIN_INFORMATIVE_WORDS,
    ProviderUnavailableError,
    SUPPORTED_PROVIDERS,
    TO_BE_CONFIRMED,
    analyze_customization_request,
    build_combined_customization_text,
    clarify_project_requirements,
    get_ai_service_status,
    get_default_orchestrator,
    load_ai_config,
    validate_analysis_response,
    validate_status_payload,
)

__all__ = [
    "AIOrchestrator",
    "AIProvider",
    "AIProviderConfig",
    "AISchemaValidationError",
    "AIServiceError",
    "CUSTOMIZATION_FIELD_LABELS",
    "LocalRulesProvider",
    "MAX_REQUEST_LENGTH",
    "MIN_INFORMATIVE_CHARS",
    "MIN_INFORMATIVE_WORDS",
    "ProviderUnavailableError",
    "SUPPORTED_PROVIDERS",
    "TO_BE_CONFIRMED",
    "analyze_customization_request",
    "build_combined_customization_text",
    "clarify_project_requirements",
    "get_ai_service_status",
    "get_default_orchestrator",
    "load_ai_config",
    "validate_analysis_response",
    "validate_status_payload",
]
