"""Modular AI requirement clarification architecture for BriefReady (Phase 1)."""

from services.ai.assistants import run_client_assistant, run_freelancer_assistant
from services.ai.intelligence import (
    compute_readiness_indicator,
    enrich_questions_and_assumptions,
)
from services.ai.orchestrator import (
    AIOrchestrator,
    analyze_customization_request,
    clarify_project_requirements,
    get_ai_service_status,
    get_default_orchestrator,
    load_ai_config,
)
from services.ai.providers.base import AIProvider, ProviderUnavailableError
from services.ai.providers.local_rules import (
    CUSTOMIZATION_FIELD_LABELS,
    LocalRulesProvider,
    build_combined_customization_text,
)
from services.ai.schemas import (
    MAX_REQUEST_LENGTH,
    MIN_INFORMATIVE_CHARS,
    MIN_INFORMATIVE_WORDS,
    SUPPORTED_PROVIDERS,
    TO_BE_CONFIRMED,
    AIProviderConfig,
    AISchemaValidationError,
    AIServiceError,
    validate_analysis_response,
    validate_status_payload,
)
from services.ai.scope_diff import compute_scope_diff
from services.ai.suitability import analyze_design_suitability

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
    "analyze_design_suitability",
    "build_combined_customization_text",
    "clarify_project_requirements",
    "compute_readiness_indicator",
    "compute_scope_diff",
    "enrich_questions_and_assumptions",
    "get_ai_service_status",
    "get_default_orchestrator",
    "load_ai_config",
    "run_client_assistant",
    "run_freelancer_assistant",
    "validate_analysis_response",
    "validate_status_payload",
]
