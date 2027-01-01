"""Unit and architecture tests for BriefReady's modular AI layer (Phase 1)."""

from __future__ import annotations

import copy
import tempfile
import unittest
from pathlib import Path
from typing import Any

from app import create_app
from services import ai_service
from services.localization import format_currency, format_ist, format_ist_date
from services.ai import (
    AIOrchestrator,
    AIProvider,
    AIProviderConfig,
    AISchemaValidationError,
    LocalRulesProvider,
    ProviderUnavailableError,
    validate_analysis_response,
    validate_status_payload,
)


def _sample_design_context() -> dict[str, Any]:
    return {
        "title": "Threadline Apparel Storefront",
        "category": "E-commerce",
        "freelancer_name": "Demo",
        "base_price": 1150.0,
        "currency": "INR",
        "delivery_days": 16,
        "included_pages": ["Home", "Shop"],
        "is_demo": True,
    }


def _sample_customization() -> dict[str, str]:
    return {
        "color_changes": "darker navy",
        "font_preferences": "Inter",
        "layout_changes": "simpler hero",
        "pages_changes": "add FAQ; not sure about blog",
        "features_to_add": "browse products and WhatsApp",
        "content_changes": "replace demo photos",
        "reference_url": "https://example.com",
        "additional_instructions": "haven't decided my budget",
    }


class _StubExternalProvider:
    """Test-only fake provider verifying orchestrator selection, validation, and fallback."""

    def __init__(
        self,
        *,
        name: str = "openai",
        error: Exception | None = None,
        response: dict[str, Any] | None = None,
    ) -> None:
        self.name = name
        self.is_external = True
        self._error = error
        self._response = response

    def clarify(
        self,
        raw_idea: str,
        *,
        design_context: dict[str, Any] | None = None,
        status_mode: str = "external_provider_active",
        config: AIProviderConfig | None = None,
    ) -> dict[str, Any]:
        del raw_idea, design_context, status_mode, config
        if self._error is not None:
            raise self._error
        return copy.deepcopy(self._response or {})

    def analyze_customization(
        self,
        design_context: dict[str, Any],
        customization: dict[str, str],
        *,
        status_mode: str = "external_provider_active",
        config: AIProviderConfig | None = None,
    ) -> dict[str, Any]:
        del design_context, customization, status_mode, config
        if self._error is not None:
            raise self._error
        return copy.deepcopy(self._response or {})


class TestAIPhase1Architecture(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self._tmp.name) / "ai_test.db")
        self.app = create_app(
            "testing",
            config_overrides={
                "DATABASE_PATH": self.db_path,
                "ENABLE_DEMO_SEED": True,
                "AI_PROVIDER": "",
                "AI_API_KEY": "",
                "AI_MODEL": "",
            },
        )
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_local_provider_satisfies_protocol(self) -> None:
        provider = LocalRulesProvider()
        self.assertIsInstance(provider, AIProvider)
        self.assertEqual(provider.name, "rule_based_local")
        self.assertFalse(provider.is_external)

    def test_provider_config_repr_redacts_api_key(self) -> None:
        secret = "sk-super-secret-value-12345"
        cfg = AIProviderConfig(provider="openai", api_key=secret, model="test-model", timeout_seconds=15)
        self.assertNotIn(secret, repr(cfg))
        self.assertIn("api_key_set=True", repr(cfg))

    def test_facade_exports_and_default_status_honesty(self) -> None:
        with self.app.app_context():
            status = ai_service.get_ai_service_status()
        validate_status_payload(status)
        self.assertFalse(status["configured"])
        self.assertFalse(status["llm_connected"])
        self.assertEqual(status["engine"], "rule_based_local")
        self.assertEqual(status["mode"], "local_rule_based")

    def test_status_variants_without_external_adapter(self) -> None:
        orch = AIOrchestrator()

        invalid_cfg = AIProviderConfig(provider="unknown", api_key="k", model="", timeout_seconds=10)
        s_invalid = orch.get_status(invalid_cfg)
        self.assertEqual(s_invalid["mode"], "local_rule_based_invalid_provider")
        self.assertFalse(s_invalid["llm_connected"])

        missing_key_cfg = AIProviderConfig(provider="gemini", api_key="", model="", timeout_seconds=10)
        s_missing = orch.get_status(missing_key_cfg)
        self.assertEqual(s_missing["mode"], "local_rule_based_missing_key")
        self.assertFalse(s_missing["llm_connected"])

        pending_cfg = AIProviderConfig(provider="openai", api_key="sk-test-key", model="m1", timeout_seconds=10)
        s_pending = orch.get_status(pending_cfg)
        self.assertTrue(s_pending["configured"])
        self.assertFalse(s_pending["llm_connected"])
        self.assertEqual(s_pending["engine"], "rule_based_local")
        self.assertEqual(s_pending["mode"], "configured_pending_adapter")
        self.assertNotIn("sk-test-key", str(s_pending))

    def test_clarify_clothing_sample_and_validation_rules(self) -> None:
        with self.app.app_context():
            res = ai_service.clarify_project_requirements(
                "I need a modern website for my clothing business. "
                "Customers should browse products and contact me. "
                "I haven't decided my budget or how many pages I need."
            )
            validate_analysis_response(res, analysis_kind="clarification")
            self.assertEqual(res["engine"], "rule_based_local")
            self.assertFalse(res["llm_connected"])
            self.assertEqual(res["detected_context"]["business_type"], "Clothing / Apparel")
            self.assertEqual(res["detected_context"]["budget"], "To be confirmed")
            self.assertEqual(res["detected_context"]["pages_summary"], "To be confirmed")
            self.assertEqual(res["input_quality"]["status"], "sufficient")

            short = ai_service.clarify_project_requirements("Need site")
            validate_analysis_response(short, analysis_kind="clarification")
            self.assertEqual(short["input_quality"]["status"], "too_brief")
            self.assertGreaterEqual(len(short["input_quality"]["guidance"]), 3)

            with self.assertRaises(ValueError):
                ai_service.clarify_project_requirements("   ")
            with self.assertRaises(ValueError):
                ai_service.clarify_project_requirements(123)  # type: ignore[arg-type]
            with self.assertRaises(ValueError):
                ai_service.clarify_project_requirements("a" * (ai_service.MAX_REQUEST_LENGTH + 1))

    def test_customization_analysis_preserves_contract(self) -> None:
        with self.app.app_context():
            res = ai_service.analyze_customization_request(
                _sample_design_context(),
                _sample_customization(),
            )
        validate_analysis_response(res, analysis_kind="customization")
        self.assertEqual(res["engine"], "rule_based_local")
        self.assertFalse(res["llm_connected"])
        self.assertEqual(res["detected_context"]["budget"], "To be confirmed")
        self.assertEqual(res["detected_context"]["base_price_display"], "₹1,150.00")

    def test_india_localization_formats_currency_and_ist_dates(self) -> None:
        self.assertEqual(format_currency(150000, "INR"), "₹1,50,000.00")
        self.assertEqual(format_currency(1150, "INR"), "₹1,150.00")
        self.assertEqual(format_ist("2026-12-31 18:30:00"), "01-01-2027, 12:00 AM")
        self.assertEqual(format_ist_date("2026-12-31 18:30:00"), "01-01-2027")

    def test_orchestrator_falls_back_on_error_and_redacts_secret(self) -> None:
        secret = "sk-do-not-expose-me-999"
        cfg = AIProviderConfig(provider="openai", api_key=secret, model="stub", timeout_seconds=10)
        orch = AIOrchestrator(
            external_providers={
                "openai": _StubExternalProvider(
                    error=ProviderUnavailableError(f"Upstream rejected key {secret}")
                )
            }
        )
        res = orch.clarify("Need a modern portfolio site with gallery and contact page", config=cfg)
        self.assertEqual(res["engine"], "rule_based_local")
        self.assertFalse(res["llm_connected"])
        self.assertTrue(res["fallback_used"])
        self.assertNotIn(secret, res["fallback_reason"])
        self.assertIn("[REDACTED]", res["fallback_reason"])

    def test_orchestrator_rejects_malformed_external_response_and_falls_back(self) -> None:
        cfg = AIProviderConfig(provider="openai", api_key="sk-test", model="stub", timeout_seconds=10)
        bad_response = {"engine": "openai", "api_key": "leaked"}
        orch = AIOrchestrator(
            external_providers={"openai": _StubExternalProvider(response=bad_response)}
        )
        res = orch.analyze_customization(
            _sample_design_context(),
            _sample_customization(),
            config=cfg,
        )
        self.assertEqual(res["engine"], "rule_based_local")
        self.assertTrue(res["fallback_used"])
        self.assertNotIn("api_key", res)

    def test_orchestrator_accepts_valid_external_adapter_response(self) -> None:
        cfg = AIProviderConfig(provider="openai", api_key="sk-test", model="stub", timeout_seconds=10)
        valid_payload = LocalRulesProvider().clarify("Need a modern portfolio site with gallery")
        valid_payload["engine"] = "openai"
        valid_payload["llm_connected"] = True
        valid_payload["provider_status"] = "external_provider_active"

        orch = AIOrchestrator(
            external_providers={"openai": _StubExternalProvider(response=valid_payload)}
        )
        status = orch.get_status(cfg)
        self.assertTrue(status["llm_connected"])
        self.assertEqual(status["engine"], "openai")

        res = orch.clarify("Need a modern portfolio site with gallery", config=cfg)
        self.assertEqual(res["engine"], "openai")
        self.assertTrue(res["llm_connected"])

    def test_schema_validator_rejects_invalid_and_secret_payloads(self) -> None:
        valid = LocalRulesProvider().clarify("Need a modern business website with contact page")
        validate_analysis_response(valid, analysis_kind="clarification")

        with_extra = copy.deepcopy(valid)
        with_extra["unexpected"] = True
        with self.assertRaises(AISchemaValidationError):
            validate_analysis_response(with_extra)

        with_secret = copy.deepcopy(valid)
        with_secret["detected_context"]["api_key"] = "oops"
        with self.assertRaises(AISchemaValidationError):
            validate_analysis_response(with_secret)

        missing_section = copy.deepcopy(valid)
        del missing_section["sections"]["missing_decisions"]
        with self.assertRaises(AISchemaValidationError):
            validate_analysis_response(missing_section)

        bad_status = {"configured": False, "llm_connected": False}
        with self.assertRaises(AISchemaValidationError):
            validate_status_payload(bad_status)

    def test_existing_http_routes_unchanged(self) -> None:
        st = self.client.get("/api/ai/status")
        self.assertEqual(st.status_code, 200)
        self.assertFalse(st.get_json()["llm_connected"])

        cl = self.client.post(
            "/api/ai/clarify",
            json={
                "request": (
                    "I need a modern website for my clothing business. "
                    "Customers should browse products and contact me. "
                    "I haven't decided my budget or how many pages I need."
                )
            },
        )
        self.assertEqual(cl.status_code, 200)
        validate_analysis_response(cl.get_json(), analysis_kind="clarification")

        design_id = self.client.get("/api/designs").get_json()["designs"][0]["id"]
        ca = self.client.post(
            f"/api/designs/{design_id}/analyze-customization",
            json={"color_changes": "navy #102B63", "layout_changes": "simpler hero"},
        )
        self.assertEqual(ca.status_code, 200)
        validate_analysis_response(ca.get_json(), analysis_kind="customization")

        cs = self.client.post(
            f"/api/designs/{design_id}/customize",
            json={"color_changes": "navy #102B63", "base_price": 1.0},
        )
        self.assertEqual(cs.status_code, 201)
        self.assertNotEqual(cs.get_json()["design_base_price_snapshot"], 1.0)


if __name__ == "__main__":
    unittest.main()
