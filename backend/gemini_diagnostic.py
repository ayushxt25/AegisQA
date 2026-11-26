"""One-shot, parent-only Gemini request-compatibility diagnostic."""
from __future__ import annotations

import argparse
import json
import os
import threading
import uuid
from dataclasses import replace
from typing import Any, Mapping, Optional

from backend.agent_contracts import FIXTURE_ORIGIN
from backend.gemini_provider import (
    VALIDATED_TEXT_JSON_MODE, _ACTION_SCHEMA, GeminiPlanningProvider,
    GeminiPlanningSettings, _build_sdk_client,
)
from backend.planning import PlanningProviderError, PlanningRequest

DIAGNOSTIC_OPT_IN = "AEGISQA_ENABLE_GEMINI_HTTP400_DIAGNOSTIC"
VARIANTS = frozenset(("A", "B", "C", "D", "E", "F"))
_MINIMAL_SCHEMA = {"type": "object", "properties": {"kind": {"type": "string"}}, "required": ["kind"]}
_used = False
_lock = threading.Lock()


def _request() -> PlanningRequest:
    ids = [str(uuid.uuid4()) for _ in range(5)]
    return PlanningRequest.from_dict({
        "type": "planning_request", "schema_version": "1.0", "planning_request_id": str(uuid.uuid4()),
        "project_id": ids[0], "execution_job_id": ids[1], "execution_attempt_id": ids[2], "browser_target_version_id": ids[3], "test_definition_version_id": ids[4],
        "fixture_identity": "aegisqa-controlled-fixture", "allowed_origin": FIXTURE_ORIGIN, "scenario_id": "fixture_increment_v1", "objective": "increment_counter_once", "step_index": 0,
        "observation": {"current_url_approved": False, "permitted_elements": []}, "recent_actions": [], "action_budget": 3, "remaining_action_budget": 3, "model_call_budget": 3, "remaining_model_calls": 3, "remaining_deadline_ms": 30000,
    })


def _config(types: Any, variant: str, full: Any, settings: GeminiPlanningSettings):
    if variant == "A": return None
    if variant == "B": return types.GenerateContentConfig(response_mime_type="application/json")
    if variant == "C": return types.GenerateContentConfig(response_mime_type="application/json", response_json_schema=_MINIMAL_SCHEMA)
    if variant == "D": return types.GenerateContentConfig(response_mime_type="application/json", response_json_schema=_ACTION_SCHEMA)
    if variant == "F": return types.GenerateContentConfig(max_output_tokens=settings.max_output_tokens, temperature=0)
    return full


def _valid(text: Any, variant: str) -> bool:
    if variant == "A" or not isinstance(text, str): return False
    try: value = json.loads(text)
    except (TypeError, ValueError): return False
    if variant == "B": return True
    if variant == "C": return isinstance(value, dict) and isinstance(value.get("kind"), str)
    return isinstance(value, dict) and frozenset(value) == {"kind", "target", "value"}


def _run_variant(settings: GeminiPlanningSettings, variant: str, genai: Any, types: Any) -> dict:
    request_settings = replace(settings, response_mode=VALIDATED_TEXT_JSON_MODE) if variant == "F" else settings
    client, full = _build_sdk_client(genai, types, request_settings)
    request = _request()
    contents = "Return OK." if variant in {"A", "B", "C", "D"} else GeminiPlanningProvider(request_settings, client, full)._context(request)
    try:
        response = client.models.generate_content(model=settings.model, contents=contents, config=_config(types, variant, full, request_settings))
        return {"variant": variant, "success": True, "http_status": None, "provider_code": None, "valid_structured_output": _valid(getattr(response, "text", None), variant)}
    except Exception as error:
        status, code, _, _ = GeminiPlanningProvider._error_details(error)
        return {"variant": variant, "success": False, "http_status": status, "provider_code": code, "valid_structured_output": False}
    finally:
        close = getattr(client, "close", None)
        if callable(close): close()


def run_one_diagnostic(variant: str, environ: Optional[Mapping[str, str]] = None) -> dict:
    values = os.environ if environ is None else environ
    if variant not in VARIANTS or values.get(DIAGNOSTIC_OPT_IN, "false").strip().lower() != "true": raise PlanningProviderError("configuration_failed")
    global _used
    with _lock:
        if _used: raise PlanningProviderError("configuration_failed")
        _used = True
    try:
        from google import genai
        from google.genai import types
        return _run_variant(GeminiPlanningSettings.from_environment(values), variant, genai, types)
    except PlanningProviderError: raise
    except Exception:
        return {"variant": variant, "success": False, "http_status": None, "provider_code": None, "valid_structured_output": False}


def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--variant", choices=sorted(VARIANTS), required=True)
    variant = parser.parse_args().variant
    try: output, status = run_one_diagnostic(variant), 0
    except PlanningProviderError: output, status = {"variant": variant, "success": False, "http_status": None, "provider_code": None, "valid_structured_output": False}, 2
    print(json.dumps(output, sort_keys=True)); return status


if __name__ == "__main__": raise SystemExit(main())
