"""Opt-in, non-durable Gemini fixture runner tests."""
from __future__ import annotations

import json
import os
import sys
import types as stdlib_types
import unittest

from backend.gemini_provider import GeminiPlanningProvider, GeminiPlanningSettings
from backend.live_gemini_fixture import (
    LIVE_FIXTURE_OPT_IN,
    require_live_fixture_opt_in,
    run_live_gemini_fixture,
    safe_live_fixture_diagnostics,
)
from backend.planning import PlanningBroker, PlanningProviderError, PlanningRequest
from tests.test_docker_sandbox import _agent_request
from tests.test_planning import request_payload


class _UnusedSandbox:
    def run_brokered_agent_fixture(self, *args, **kwargs):
        raise AssertionError("Docker must not start before live configuration is valid")


class _SdkResponse:
    text = '{"kind":"finish","target":null,"value":null}'
    usage_metadata = type("Usage", (), {"prompt_token_count": 1, "candidates_token_count": 1})()


class _SdkModels:
    def __init__(self): self.calls = []
    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        return _SdkResponse()


class _SdkClient:
    def __init__(self): self.models = _SdkModels()


class _SdkTypes:
    class HttpRetryOptions:
        def __init__(self, **kwargs): self.kwargs = kwargs
    class HttpOptions:
        def __init__(self, **kwargs): self.kwargs = kwargs
    class GenerateContentConfig:
        def __init__(self, **kwargs): self.kwargs = kwargs


class _CaptureSandbox:
    def run_brokered_agent_fixture(self, _image, _request, _calls, broker, **_kwargs):
        self.provider = broker.provider
        return object()


class LiveGeminiFixtureUnitTests(unittest.TestCase):
    def test_live_provider_is_default_off_and_missing_key_fails_before_dispatch(self):
        with self.assertRaises(PlanningProviderError) as context:
            require_live_fixture_opt_in({})
        self.assertEqual("configuration_failed", context.exception.category)
        with self.assertRaises(PlanningProviderError) as context:
            run_live_gemini_fixture(_UnusedSandbox(), "sha256:" + "a" * 64, _agent_request(), {LIVE_FIXTURE_OPT_IN: "true"})
        self.assertEqual("configuration_failed", context.exception.category)

    def test_provider_timeout_cannot_exceed_fixture_deadline(self):
        values = {LIVE_FIXTURE_OPT_IN: "true", "GEMINI_API_KEY": "test-key", "AEGISQA_GEMINI_TIMEOUT_SECONDS": "2"}
        with self.assertRaises(PlanningProviderError) as context:
            run_live_gemini_fixture(_UnusedSandbox(), "sha256:" + "a" * 64, _agent_request(deadline_ms=1000), values)
        self.assertEqual("configuration_failed", context.exception.category)

    def test_safe_diagnostics_exclude_prompts_and_report_assertion_state(self):
        diagnostics = safe_live_fixture_diagnostics({
            "actions": [{"kind": "navigate", "outcome": "executed"}, {"kind": "click", "outcome": "executed"}],
            "planning_provenance": [{"planning_request_id": "opaque"}, {"planning_request_id": "opaque"}],
            "completion": "assertion_failed", "assertion_verified": False,
            "safe_failure_reason": "assertion_failed", "planning_failure_category": None,
            "planning_failure_metadata": {"http_status": 404, "provider_code": "NOT_FOUND", "before_response": True},
            "raw_prompt": "must never be returned",
        })
        self.assertEqual(["click", "navigate"], diagnostics["authorized_action_types"])
        self.assertEqual(["#increment"], diagnostics["authorized_element_identifiers"])
        self.assertEqual(2, diagnostics["planning_steps"])
        self.assertFalse(diagnostics["independent_assertion_verified"])
        self.assertEqual(404, diagnostics["provider_failure"]["http_status"])
        self.assertNotIn("raw_prompt", diagnostics)

    def test_live_factory_transmits_explicit_text_mode_without_json_fields(self):
        clients = []
        client_options = []
        def client_factory(**kwargs):
            client = _SdkClient(); clients.append(client); client_options.append(kwargs); return client
        google, genai = stdlib_types.ModuleType("google"), stdlib_types.ModuleType("google.genai")
        genai.Client, genai.types, google.genai = client_factory, _SdkTypes, genai
        previous_google, previous_genai = sys.modules.get("google"), sys.modules.get("google.genai")
        sys.modules["google"], sys.modules["google.genai"] = google, genai
        try:
            modes = {}
            for mode in ("validated_text_json", "structured_json"):
                sandbox = _CaptureSandbox()
                run_live_gemini_fixture(
                    sandbox, "sha256:" + "a" * 64, _agent_request(),
                    {LIVE_FIXTURE_OPT_IN: "true", "GEMINI_API_KEY": "test-key", "AEGISQA_GEMINI_RESPONSE_MODE": mode},
                )
                sandbox.provider.plan(PlanningRequest.from_dict(request_payload()))
                call = clients[-1].models.calls[0]
                modes[mode] = (call["config"].kwargs, call["contents"], client_options[-1])
        finally:
            if previous_google is None: sys.modules.pop("google", None)
            else: sys.modules["google"] = previous_google
            if previous_genai is None: sys.modules.pop("google.genai", None)
            else: sys.modules["google.genai"] = previous_genai
        text_config, text_contents, text_client = modes["validated_text_json"]
        structured_config, _, _ = modes["structured_json"]
        self.assertNotIn("response_mime_type", text_config)
        self.assertNotIn("response_json_schema", text_config)
        self.assertEqual({"max_output_tokens", "temperature"}, set(text_config))
        self.assertEqual(0, text_config["temperature"])
        self.assertEqual(128, text_config["max_output_tokens"])
        self.assertEqual("v1", text_client["http_options"].kwargs["api_version"])
        self.assertEqual(10_000, text_client["http_options"].kwargs["timeout"])
        self.assertEqual(1, text_client["http_options"].kwargs["retry_options"].kwargs["attempts"])
        instruction, separator, planning_context = text_contents.partition("\n")
        self.assertTrue(separator)
        self.assertIn("exactly these keys: kind, target, value", instruction)
        self.assertIn("permitted_actions", json.loads(planning_context))
        self.assertEqual("application/json", structured_config["response_mime_type"])
        self.assertIn("response_json_schema", structured_config)


class _Usage:
    prompt_token_count = 10
    candidates_token_count = 2


class _Response:
    def __init__(self, action):
        self.text = json.dumps(action, separators=(",", ":"))
        self.usage_metadata = _Usage()


class _Models:
    def generate_content(self, **kwargs):
        context = json.loads(kwargs["contents"])
        action = (
            {"kind": "navigate", "target": "http://aegisqa-controlled-fixture:8080/browser", "value": None}
            if not context["recent_actions"]
            else {"kind": "click", "target": "#increment", "value": None}
        )
        return _Response(action)


class _Client:
    models = _Models()


@unittest.skipUnless(os.environ.get("AEGISQA_RUN_DOCKER_CONTAINMENT_TESTS") == "true", "set AEGISQA_RUN_DOCKER_CONTAINMENT_TESTS=true")
class GeminiFixtureDockerTests(unittest.TestCase):
    """Real Docker/Chromium IPC with a local deterministic SDK transport."""

    def test_mocked_gemini_adapter_runs_over_existing_ipc(self):
        from backend.docker_sandbox import DockerSandbox

        image, fixture = os.environ.get("AEGISQA_SANDBOX_IMAGE_ID", ""), os.environ.get("AEGISQA_FIXTURE_IMAGE_ID", "")
        if not image or not fixture:
            self.skipTest("set AEGISQA_SANDBOX_IMAGE_ID and AEGISQA_FIXTURE_IMAGE_ID")
        provider = GeminiPlanningProvider(GeminiPlanningSettings("not-a-real-key"), _Client(), {"structured": True})
        result = DockerSandbox(image).run_brokered_agent_fixture(fixture, _agent_request(), 3, PlanningBroker(provider))
        self.assertEqual("assertion_passed", result.payload["completion"])
        self.assertTrue(result.payload["assertion_verified"])
        self.assertEqual("google_genai", result.payload["planning_provenance"][0]["provider_identifier"])


@unittest.skipUnless(
    os.environ.get("AEGISQA_RUN_LIVE_GEMINI_FIXTURE_TESTS") == "true"
    and os.environ.get(LIVE_FIXTURE_OPT_IN) == "true"
    and bool(os.environ.get("GEMINI_API_KEY")),
    "set explicit live-fixture opt-in, Gemini credential, and Docker image IDs",
)
class LiveGeminiFixtureSmokeTest(unittest.TestCase):
    """Operator-run diagnostic smoke test; excluded from normal regressions and CI."""

    def test_live_gemini_returns_bounded_independent_assertion_result(self):
        from backend.docker_sandbox import DockerSandbox

        image, fixture = os.environ.get("AEGISQA_SANDBOX_IMAGE_ID", ""), os.environ.get("AEGISQA_FIXTURE_IMAGE_ID", "")
        if not image or not fixture:
            self.skipTest("set AEGISQA_SANDBOX_IMAGE_ID and AEGISQA_FIXTURE_IMAGE_ID")
        result = run_live_gemini_fixture(DockerSandbox(image), fixture, _agent_request(), os.environ)
        diagnostics = safe_live_fixture_diagnostics(result.payload)
        print(json.dumps(diagnostics, sort_keys=True))
        self.assertIn(diagnostics["completion"], {"assertion_passed", "assertion_failed", "automation_failed", "budget_exhausted", "finished_without_verified_assertion"})
        self.assertEqual(diagnostics["completion"] == "assertion_passed", diagnostics["independent_assertion_verified"])
        self.assertTrue(diagnostics["authorized_action_types"] or diagnostics["provider_failure_category"])

