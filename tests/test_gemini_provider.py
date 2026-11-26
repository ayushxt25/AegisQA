from __future__ import annotations

import unittest

from agent_runtime.actions import ActionKind
from backend.gemini_provider import (
    GeminiPlanningProvider, GeminiPlanningSettings, STRUCTURED_JSON_MODE,
    VALIDATED_TEXT_JSON_MODE, _ACTION_SCHEMA, _SYSTEM_INSTRUCTION,
    DURABLE_GEMINI_FIXTURE_OPT_IN, _build_sdk_client,
    _safe_validation_details, load_durable_gemini_worker_settings,
    validate_durable_gemini_deadline,
)
from backend.planning import PlanningBroker, PlanningProviderError, PlanningRequest
from tests.test_planning import request_payload


class Usage:
    def __init__(self, prompt=10, output=2): self.prompt_token_count, self.candidates_token_count = prompt, output


class Response:
    def __init__(self, text, usage=None): self.text, self.usage_metadata = text, usage or Usage()


class Models:
    def __init__(self, response=None, error=None): self.response, self.error, self.calls = response, error, []
    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        if self.error: raise self.error
        return self.response


class Client:
    def __init__(self, response=None, error=None): self.models = Models(response, error)


class _SdkTypes:
    class HttpRetryOptions:
        def __init__(self, **kwargs): self.kwargs = kwargs
    class HttpOptions:
        def __init__(self, **kwargs): self.kwargs = kwargs
    class GenerateContentConfig:
        def __init__(self, **kwargs): self.kwargs = kwargs


class _SdkGenai:
    captured = None
    @classmethod
    def Client(cls, **kwargs):
        cls.captured = kwargs
        return Client()


class GeminiProviderTest(unittest.TestCase):
    def request(self): return PlanningRequest.from_dict(request_payload())
    def provider(self, response=None, error=None, **settings):
        return GeminiPlanningProvider(GeminiPlanningSettings("test-key", **settings), Client(response, error), {"structured": True})

    def test_valid_action_and_finish_use_local_broker_validation(self):
        actions = (
            ("{\"kind\":\"navigate\",\"target\":\"http://aegisqa-controlled-fixture:8080/browser\",\"value\":null}", ActionKind.NAVIGATE),
            ("{\"kind\":\"click\",\"target\":\"#increment\",\"value\":null}", ActionKind.CLICK),
            ("{\"kind\":\"finish\",\"target\":null,\"value\":null}", ActionKind.FINISH),
        )
        for mode in (STRUCTURED_JSON_MODE, VALIDATED_TEXT_JSON_MODE):
            for text, expected in actions:
                with self.subTest(mode=mode, expected=expected):
                    decision = PlanningBroker(self.provider(Response(text), response_mode=mode)).propose(self.request())
                    self.assertEqual(expected, decision.action.kind)
                    self.assertNotIn("test-key", str(decision.provenance.to_dict()))

    def test_invalid_schema_action_origin_and_oversize_fail_closed(self):
        for text in (
            "[]", "{\"kind\":\"click\",\"target\":\"#evil\",\"value\":null}",
            "{\"kind\":\"navigate\",\"target\":\"https://example.com\",\"value\":null}",
            "x" * 8193, "```json\n{}\n```", "Here is your action: {}",
            "{\"kind\":\"finish\",\"kind\":\"click\",\"target\":null,\"value\":null}",
            "{\"kind\":\"finish\",\"target\":null,\"value\":null}{\"kind\":\"finish\"}",
        ):
            with self.assertRaises(PlanningProviderError) as context:
                PlanningBroker(self.provider(Response(text), response_mode=VALIDATED_TEXT_JSON_MODE)).propose(self.request())
            self.assertEqual("invalid_response", context.exception.category)

    def test_invalid_response_diagnostics_distinguish_token_limit_from_parser_rejection(self):
        valid = "{\"kind\":\"finish\",\"target\":null,\"value\":null}"
        # A complete valid action at the configured 128-token boundary remains valid.
        PlanningBroker(self.provider(Response(valid, Usage(output=128)), response_mode=VALIDATED_TEXT_JSON_MODE)).propose(self.request())
        for text, usage, reason in (
            (valid, Usage(output=129), "output_token_limit_exceeded"),
            ("{", Usage(), "response_json_invalid"),
            ("{\"kind\":\"finish\",\"kind\":\"click\",\"target\":null,\"value\":null}", Usage(), "response_duplicate_key"),
            ("```json\n{}\n```", Usage(), "response_markdown_rejected"),
        ):
            with self.subTest(reason=reason):
                with self.assertRaises(PlanningProviderError) as context:
                    PlanningBroker(self.provider(Response(text, usage), response_mode=VALIDATED_TEXT_JSON_MODE)).propose(self.request())
                self.assertEqual("invalid_response", context.exception.category)
                self.assertEqual(reason, context.exception.safe_metadata()["reason_code"])

    def test_response_shape_invalid_means_missing_or_extra_action_fields_not_types(self):
        for text in (
            "{\"kind\":\"finish\",\"target\":null}",
            "{\"kind\":\"finish\",\"target\":null,\"value\":null,\"explanation\":\"x\"}",
        ):
            with self.subTest(text=text):
                with self.assertRaises(PlanningProviderError) as context:
                    self.provider(Response(text), response_mode=VALIDATED_TEXT_JSON_MODE).plan(self.request())
                self.assertEqual("response_shape_invalid", context.exception.safe_metadata()["reason_code"])

        # The complete key set reaches the unchanged broker type/action validator.
        with self.assertRaises(PlanningProviderError) as context:
            PlanningBroker(self.provider(Response("{\"kind\":7,\"target\":null,\"value\":null}"), response_mode=VALIDATED_TEXT_JSON_MODE)).propose(self.request())
        self.assertEqual("invalid_response", context.exception.category)
        self.assertNotEqual("response_shape_invalid", context.exception.safe_metadata()["reason_code"])

    def test_configuration_error_provider_failures_and_interruption_are_safe(self):
        with self.assertRaises(PlanningProviderError) as context:
            GeminiPlanningSettings.from_environment({})
        self.assertEqual("configuration_failed", context.exception.category)
        for error, category in ((TimeoutError(), "timeout"), (type("Rate", (Exception,), {"code": 429})(), "rate_limited"), (type("Auth", (Exception,), {"code": 401})(), "authentication_failed"), (type("Down", (Exception,), {"code": 503})(), "unavailable")):
            with self.assertRaises(PlanningProviderError) as context:
                PlanningBroker(self.provider(error=error)).propose(self.request())
            self.assertEqual(category, context.exception.category)
        provider = GeminiPlanningProvider(GeminiPlanningSettings("test-key"), Client(Response("{}")), {}, interrupt_check=lambda: True)
        with self.assertRaises(PlanningProviderError) as context:
            PlanningBroker(provider).propose(self.request())
        self.assertEqual("interrupted", context.exception.category)

    def test_safe_provider_failure_mapping_retains_only_status_and_code(self):
        cases = (
            (type("BadRequest", (Exception,), {"code": 400, "message": "secret"})(), "invalid_response", 400, None),
            (type("Auth", (Exception,), {"status_code": 401, "message": "secret"})(), "authentication_failed", 401, None),
            (type("Forbidden", (Exception,), {"code": 403})(), "authentication_failed", 403, None),
            (type("Missing", (Exception,), {"code": 404, "status": "NOT_FOUND"})(), "unavailable", 404, "NOT_FOUND"),
            (type("Rate", (Exception,), {"code": 429})(), "rate_limited", 429, None),
            (type("Down", (Exception,), {"code": 503})(), "unavailable", 503, None),
            (TimeoutError("secret"), "timeout", None, None),
            (ConnectionError("secret"), "unavailable", None, None),
        )
        for error, category, status, code in cases:
            with self.subTest(category=category, status=status):
                with self.assertRaises(PlanningProviderError) as context:
                    PlanningBroker(self.provider(error=error)).propose(self.request())
                self.assertEqual(category, context.exception.category)
                self.assertEqual(status, context.exception.http_status)
                self.assertEqual(code, context.exception.provider_code)
                self.assertTrue(context.exception.before_response)
                self.assertNotIn("secret", str(context.exception.safe_metadata()))

    def test_sdk_client_uses_milliseconds_and_no_retry(self):
        settings = GeminiPlanningSettings("test-key", timeout_seconds=10)
        _, config = _build_sdk_client(_SdkGenai, _SdkTypes, settings)
        options = _SdkGenai.captured["http_options"].kwargs
        self.assertEqual("v1", options["api_version"])
        self.assertEqual(10_000, options["timeout"])
        self.assertEqual(1, options["retry_options"].kwargs["attempts"])
        self.assertEqual("application/json", config.kwargs["response_mime_type"])
        self.assertEqual(0, config.kwargs["temperature"])
        schema = config.kwargs["response_json_schema"]
        self.assertEqual([{"type": "string"}, {"type": "null"}], schema["properties"]["target"]["anyOf"])
        self.assertEqual([{"type": "string"}, {"type": "null"}], schema["properties"]["value"]["anyOf"])
        self.assertNotIn("type", schema["properties"]["target"])

    def test_text_json_mode_omits_structured_output_fields_and_default_is_structured(self):
        self.assertEqual(STRUCTURED_JSON_MODE, GeminiPlanningSettings("test-key").response_mode)
        _, structured = _build_sdk_client(_SdkGenai, _SdkTypes, GeminiPlanningSettings("test-key"))
        _, text = _build_sdk_client(_SdkGenai, _SdkTypes, GeminiPlanningSettings("test-key", response_mode=VALIDATED_TEXT_JSON_MODE))
        self.assertIn("response_mime_type", structured.kwargs)
        self.assertIn("response_json_schema", structured.kwargs)
        self.assertNotIn("response_mime_type", text.kwargs)
        self.assertNotIn("response_json_schema", text.kwargs)
        self.assertNotIn("system_instruction", text.kwargs)
        self.assertEqual(0, text.kwargs["temperature"])
        with self.assertRaises(ValueError):
            GeminiPlanningSettings("test-key", response_mode="fallback")

    def test_durable_worker_gemini_opt_in_is_parent_only_and_fail_closed(self):
        self.assertIsNone(load_durable_gemini_worker_settings({}, 30, True))
        values = {
            DURABLE_GEMINI_FIXTURE_OPT_IN: "true", "GEMINI_API_KEY": "test-key",
            "AEGISQA_GEMINI_RESPONSE_MODE": VALIDATED_TEXT_JSON_MODE,
            "AEGISQA_GEMINI_TIMEOUT_SECONDS": "10",
        }
        settings = load_durable_gemini_worker_settings(values, 30, True)
        self.assertEqual(VALIDATED_TEXT_JSON_MODE, settings.response_mode)
        invalid_cases = (
            ({DURABLE_GEMINI_FIXTURE_OPT_IN: "true", "AEGISQA_GEMINI_RESPONSE_MODE": VALIDATED_TEXT_JSON_MODE}, 30, True),
            ({**values, "AEGISQA_GEMINI_RESPONSE_MODE": STRUCTURED_JSON_MODE}, 30, True),
            (values, 10, True),
            (values, 30, False),
        )
        for candidate, lease, fixtures in invalid_cases:
            with self.subTest(lease=lease, fixtures=fixtures):
                with self.assertRaises(PlanningProviderError) as context:
                    load_durable_gemini_worker_settings(candidate, lease, fixtures)
                self.assertEqual("configuration_failed", context.exception.category)
        validate_durable_gemini_deadline(settings, 11_000)
        with self.assertRaises(PlanningProviderError):
            validate_durable_gemini_deadline(settings, 10_000)

    def test_sdk_timeout_class_name_is_not_mislabeled_unavailable(self):
        error = type("ReadTimeout", (Exception,), {})()
        with self.assertRaises(PlanningProviderError) as context:
            PlanningBroker(self.provider(error=error)).propose(self.request())
        self.assertEqual("timeout", context.exception.category)

    def test_structured_validation_details_are_allowlisted_and_redacted(self):
        field, reason = _safe_validation_details([{
            "fieldViolations": [{"field": "generation_config.response_json_schema", "description": "key=secret"}],
            "reason": "BAD_REQUEST", "message": "secret",
        }])
        self.assertEqual("generation_config.response_json_schema", field)
        self.assertEqual("BAD_REQUEST", reason)
        self.assertEqual((None, None), _safe_validation_details([{"fieldViolations": [{"field": "bad path?"}], "reason": "has space"}]))

    def test_installed_sdk_accepts_the_bounded_structured_configuration_offline(self):
        try:
            from google.genai import types
        except ImportError:
            self.skipTest("google-genai is not installed in this host")
        config = types.GenerateContentConfig(
            system_instruction=_SYSTEM_INSTRUCTION,
            response_mime_type="application/json",
            response_json_schema=_ACTION_SCHEMA,
            max_output_tokens=128,
            temperature=0,
        )
        serialized = config.model_dump(by_alias=True, exclude_none=True)
        self.assertEqual("application/json", serialized["responseMimeType"])
        self.assertEqual(_ACTION_SCHEMA, serialized["responseJsonSchema"])
        self.assertEqual(128, serialized["maxOutputTokens"])

    def test_token_budget_and_prompt_are_bounded(self):
        provider = self.provider(Response("{\"kind\":\"finish\",\"target\":null,\"value\":null}", Usage(4096, 128)), max_cumulative_input_tokens=100, max_cumulative_output_tokens=128)
        with self.assertRaises(PlanningProviderError) as context:
            PlanningBroker(provider).propose(self.request())
        self.assertEqual("budget_exhausted", context.exception.category)
        provider = self.provider(Response("{\"kind\":\"finish\",\"target\":null,\"value\":null}"))
        PlanningBroker(provider).propose(self.request())
        import json
        context = provider.client.models.calls[0]["contents"]
        context_data = json.loads(context)
        self.assertNotIn("test-key", context)
        self.assertEqual(["http://aegisqa-controlled-fixture:8080/browser"], context_data["permitted_actions"]["navigate"])
        self.assertEqual(["#increment"], context_data["permitted_actions"]["click"])
        text_provider = self.provider(Response("{\"kind\":\"finish\",\"target\":null,\"value\":null}"), response_mode=VALIDATED_TEXT_JSON_MODE)
        PlanningBroker(text_provider).propose(self.request())
        text_context = text_provider.client.models.calls[0]["contents"]
        instruction, separator, text_payload = text_context.partition("\n")
        self.assertTrue(separator)
        self.assertIn("exactly these keys: kind, target, value", instruction)
        self.assertIn('{"kind":"navigate","target":"<approved URL>","value":null}', instruction)
        self.assertIn('{"kind":"click","target":"#increment","value":null}', instruction)
        self.assertIn('{"kind":"finish","target":null,"value":null}', instruction)
        self.assertIn("Do not add fields, markdown, or prose.", instruction)
        self.assertEqual(["#increment"], json.loads(text_payload)["permitted_actions"]["click"])
