"""AI orchestrator managing provider selection, strict validation, and explicit fallback."""

from __future__ import annotations

import logging
from typing import Any

from flask import current_app

from services.ai.providers.base import AIProvider, ProviderUnavailableError
from services.ai.providers.local_rules import LocalRulesProvider
from services.ai.schemas import (
    MAX_REQUEST_LENGTH,
    SUPPORTED_PROVIDERS,
    AIProviderConfig,
    AISchemaValidationError,
    AIServiceError,
    validate_analysis_response,
    validate_status_payload,
)

logger = logging.getLogger(__name__)
LOCAL_PROVIDER_NAME = "rule_based_local"


def load_ai_config() -> AIProviderConfig:
    """Read AI configuration values from the active Flask application."""
    return AIProviderConfig(
        provider=str(current_app.config.get("AI_PROVIDER") or "").strip().lower(),
        api_key=str(current_app.config.get("AI_API_KEY") or "").strip(),
        model=str(current_app.config.get("AI_MODEL") or "").strip(),
        timeout_seconds=int(current_app.config.get("AI_TIMEOUT_SECONDS") or 30),
    )


def _sanitize_error_reason(exc: Exception, cfg: AIProviderConfig) -> str:
    """Format a safe fallback reason guaranteed never to contain API keys."""
    raw = str(exc).strip() or type(exc).__name__
    if cfg.api_key:
        raw = raw.replace(cfg.api_key, "[REDACTED]")
    return raw[:240]


class AIOrchestrator:
    """Coordinates provider selection, schema enforcement, and safe local fallback."""

    def __init__(
        self,
        local_provider: AIProvider | None = None,
        external_providers: dict[str, AIProvider] | None = None,
    ) -> None:
        self._local_provider: AIProvider = local_provider or LocalRulesProvider()
        self._external_providers: dict[str, AIProvider] = dict(external_providers or {})

    def register_provider(self, name: str, provider: AIProvider) -> None:
        """Register an external provider adapter by normalized name."""
        key = name.strip().lower()
        if not key or key == LOCAL_PROVIDER_NAME:
            raise ValueError(f"Invalid external provider name: {name!r}")
        self._external_providers[key] = provider

    def has_live_adapter(self, provider_name: str | None) -> bool:
        if not provider_name:
            return False
        return provider_name.strip().lower() in self._external_providers

    def get_status(self, config: AIProviderConfig | None = None) -> dict[str, Any]:
        """Return validated runtime status without exposing credentials."""
        cfg = config if config is not None else load_ai_config()

        if cfg.is_configured:
            has_adapter = self.has_live_adapter(cfg.provider)
            payload = {
                "configured": True,
                "llm_connected": has_adapter,
                "engine": cfg.provider if has_adapter else LOCAL_PROVIDER_NAME,
                "mode": "external_provider_active" if has_adapter else "configured_pending_adapter",
                "provider": cfg.provider,
                "model": cfg.model or None,
                "supported_providers": list(SUPPORTED_PROVIDERS),
                "message": (
                    f"External provider '{cfg.provider}' adapter is registered and active."
                    if has_adapter
                    else (
                        f"Credentials detected for '{cfg.provider}', but live LLM adapter calls "
                        "are not enabled yet. Local rule-based clarification is active."
                    )
                ),
            }
            return validate_status_payload(payload)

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

        payload = {
            "configured": False,
            "llm_connected": False,
            "engine": LOCAL_PROVIDER_NAME,
            "mode": mode,
            "provider": cfg.provider or None,
            "model": cfg.model or None,
            "supported_providers": list(SUPPORTED_PROVIDERS),
            "message": reason,
        }
        return validate_status_payload(payload)

    def _select_provider(self, cfg: AIProviderConfig) -> AIProvider:
        if cfg.is_configured:
            adapter = self._external_providers.get(cfg.provider)
            if adapter is not None:
                return adapter
        return self._local_provider

    def _execute_with_fallback(
        self,
        *,
        operation: str,
        analysis_kind: str,
        config: AIProviderConfig | None,
        runner: Any,
    ) -> dict[str, Any]:
        cfg = config if config is not None else load_ai_config()
        status = self.get_status(cfg)
        provider = self._select_provider(cfg)

        if provider is self._local_provider:
            result = runner(self._local_provider, status["mode"], cfg)
            return validate_analysis_response(result, analysis_kind=analysis_kind)

        try:
            result = runner(provider, status["mode"], cfg)
            return validate_analysis_response(result, analysis_kind=analysis_kind)
        except (ProviderUnavailableError, AISchemaValidationError, AIServiceError, NotImplementedError, TimeoutError, OSError) as exc:
            safe_reason = _sanitize_error_reason(exc, cfg)
            logger.warning(
                "AI provider '%s' failed during %s; falling back to %s (%s).",
                provider.name,
                operation,
                self._local_provider.name,
                safe_reason,
            )
            fallback_result = runner(self._local_provider, "local_rule_based_fallback", cfg)
            fallback_result["fallback_used"] = True
            fallback_result["fallback_reason"] = safe_reason
            return validate_analysis_response(fallback_result, analysis_kind=analysis_kind)

    def clarify(
        self,
        raw_idea: str,
        design_context: dict[str, Any] | None = None,
        *,
        config: AIProviderConfig | None = None,
    ) -> dict[str, Any]:
        """Validate input and return schema-verified clarification results."""
        if not isinstance(raw_idea, str):
            raise ValueError("Project request must be provided as text.")
        if not raw_idea.strip():
            raise ValueError("Please describe your website idea before analyzing requirements.")
        if len(raw_idea) > MAX_REQUEST_LENGTH:
            raise ValueError(
                f"Please keep your project request under {MAX_REQUEST_LENGTH} characters."
            )

        return self._execute_with_fallback(
            operation="clarify",
            analysis_kind="clarification",
            config=config,
            runner=lambda p, mode, cfg: p.clarify(
                raw_idea=raw_idea,
                design_context=design_context,
                status_mode=mode,
                config=cfg,
            ),
        )

    def analyze_customization(
        self,
        design_context: dict[str, Any],
        customization: dict[str, str],
        *,
        config: AIProviderConfig | None = None,
    ) -> dict[str, Any]:
        """Analyze design customization fields and return schema-verified results."""
        return self._execute_with_fallback(
            operation="analyze_customization",
            analysis_kind="customization",
            config=config,
            runner=lambda p, mode, cfg: p.analyze_customization(
                design_context=design_context,
                customization=customization,
                status_mode=mode,
                config=cfg,
            ),
        )


_default_orchestrator = AIOrchestrator()


def get_default_orchestrator() -> AIOrchestrator:
    """Return the process-wide default orchestrator (local rules only in Phase 1)."""
    return _default_orchestrator


def get_ai_service_status() -> dict[str, Any]:
    return _default_orchestrator.get_status()


def clarify_project_requirements(
    raw_idea: str,
    design_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return _default_orchestrator.clarify(raw_idea=raw_idea, design_context=design_context)


def analyze_customization_request(
    design_context: dict[str, Any],
    customization: dict[str, str],
) -> dict[str, Any]:
    return _default_orchestrator.analyze_customization(
        design_context=design_context,
        customization=customization,
    )
