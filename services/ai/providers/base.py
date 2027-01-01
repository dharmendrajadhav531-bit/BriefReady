"""Base protocol and exception for pluggable AI analysis providers."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from services.ai.schemas import AIProviderConfig, AIServiceError


class ProviderUnavailableError(AIServiceError):
    """Raised when a requested provider cannot execute (unconfigured, unimplemented, or error)."""


@runtime_checkable
class AIProvider(Protocol):
    """Contract implemented by local and future external AI providers."""

    name: str
    is_external: bool

    def clarify(
        self,
        raw_idea: str,
        *,
        design_context: dict[str, Any] | None = None,
        status_mode: str = "local_rule_based",
        config: AIProviderConfig | None = None,
    ) -> dict[str, Any]:
        """Convert a raw website project request into structured A-G sections."""
        ...

    def analyze_customization(
        self,
        design_context: dict[str, Any],
        customization: dict[str, str],
        *,
        status_mode: str = "local_rule_based",
        config: AIProviderConfig | None = None,
    ) -> dict[str, Any]:
        """Analyze structured design customization fields into A-G sections."""
        ...
