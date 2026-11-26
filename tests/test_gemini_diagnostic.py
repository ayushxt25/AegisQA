from __future__ import annotations
import sys
import types as stdlib_types
import unittest
import backend.gemini_diagnostic as diagnostic
from backend.gemini_provider import (
    VALIDATED_TEXT_JSON_MODE, GeminiPlanningProvider, GeminiPlanningSettings,
    _build_sdk_client,
)
from backend.planning import PlanningProviderError

class _Response:
    def __init__(self, text): self.text = text
class _Models:
    def __init__(self, response=None, error=None): self.response, self.error, self.calls = response, error, []
    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        if self.error: raise self.error
        return self.response
class _Client:
    def __init__(self, response=None, error=None): self.models, self.closed = _Models(response, error), False
    def close(self): self.closed = True
class _Genai:
    client = None
    @classmethod
    def Client(cls, **kwargs): return cls.client
class _Types:
    class HttpRetryOptions:
        def __init__(self, **kwargs): self.kwargs = kwargs
    class HttpOptions:
        def __init__(self, **kwargs): self.kwargs = kwargs
    class GenerateContentConfig:
        def __init__(self, **kwargs): self.kwargs = kwargs

class GeminiDiagnosticTest(unittest.TestCase):
    def setUp(self): diagnostic._used = False
    def tearDown(self): diagnostic._used = False
    def test_variants_are_independent_and_redacted(self):
        calls = {}
        for variant, text, valid in (("A", "OK", False), ("B", "{}", True), ("C", '{"kind":"x"}', True), ("D", '{"kind":"finish","target":null,"value":null}', True), ("E", '{"kind":"finish","target":null,"value":null}', True), ("F", '{"kind":"finish","target":null,"value":null}', True)):
            with self.subTest(variant=variant):
                _Genai.client = _Client(_Response(text)); result = diagnostic._run_variant(GeminiPlanningSettings("test-key"), variant, _Genai, _Types)
                self.assertEqual((variant, True, valid), (result["variant"], result["success"], result["valid_structured_output"])); self.assertTrue(_Genai.client.closed); self.assertNotIn("contents", result)
                calls[variant] = _Genai.client.models.calls[0]
        # A/B deliberately share the exact model and literal content.  The
        # diagnostic adds only JSON MIME configuration for B; schema, system
        # instruction, temperature, and token settings are absent in B.
        self.assertEqual(calls["A"]["model"], calls["B"]["model"])
        self.assertEqual(calls["A"]["contents"], calls["B"]["contents"])
        self.assertIsNone(calls["A"]["config"])
        self.assertEqual({"response_mime_type": "application/json"}, calls["B"]["config"].kwargs)

    def test_variant_f_matches_validated_text_request_after_instruction_moves_to_contents(self):
        settings = GeminiPlanningSettings("test-key", response_mode=VALIDATED_TEXT_JSON_MODE)
        _Genai.client = _Client(_Response('{"kind":"finish","target":null,"value":null}'))
        diagnostic._run_variant(settings, "F", _Genai, _Types)
        variant_call = _Genai.client.models.calls[0]

        _Genai.client = _Client(_Response('{"kind":"finish","target":null,"value":null}'))
        client, config = _build_sdk_client(_Genai, _Types, settings)
        provider = GeminiPlanningProvider(settings, client, config)
        provider.plan(diagnostic._request())
        text_call = client.models.calls[0]

        self.assertEqual(variant_call["model"], text_call["model"])
        self.assertEqual(variant_call["contents"], text_call["contents"])
        self.assertEqual(
            variant_call["config"].kwargs,
            text_call["config"].kwargs,
        )
    def test_failure_is_safe_and_one_shot_requires_opt_in(self):
        with self.assertRaises(PlanningProviderError): diagnostic.run_one_diagnostic("A", {})
        _Genai.client = _Client(error=type("Invalid", (Exception,), {"code": 400, "status": "INVALID_ARGUMENT", "message": "secret"})())
        google, genai = stdlib_types.ModuleType("google"), stdlib_types.ModuleType("google.genai")
        genai.Client, genai.types, google.genai = _Genai.Client, _Types, genai
        prior_google, prior_genai = sys.modules.get("google"), sys.modules.get("google.genai")
        sys.modules["google"], sys.modules["google.genai"] = google, genai
        try: result = diagnostic.run_one_diagnostic("D", {diagnostic.DIAGNOSTIC_OPT_IN: "true", "GEMINI_API_KEY": "test-key"})
        finally:
            if prior_google is None: sys.modules.pop("google", None)
            else: sys.modules["google"] = prior_google
            if prior_genai is None: sys.modules.pop("google.genai", None)
            else: sys.modules["google.genai"] = prior_genai
        self.assertEqual((400, "INVALID_ARGUMENT"), (result["http_status"], result["provider_code"])); self.assertNotIn("secret", str(result))
        with self.assertRaises(PlanningProviderError): diagnostic.run_one_diagnostic("D", {diagnostic.DIAGNOSTIC_OPT_IN: "true", "GEMINI_API_KEY": "test-key"})
