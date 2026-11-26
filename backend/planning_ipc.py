"""Private, bounded JSON-lines framing for fixture planning exchanges."""
from __future__ import annotations

import json
import uuid
from typing import Any, Mapping, Tuple

from backend.agent_contracts import FixtureAgentRequest
from backend.planning import MAX_MODEL_CALLS, PlanningContractError, PlanningRequest, PlanningResponse


IPC_SCHEMA_VERSION = "1.0"
MAX_IPC_MESSAGE_BYTES = 12288
_REQUEST_FRAME_KEYS = frozenset(("type", "schema_version", "sequence", "payload"))
_RESPONSE_FRAME_KEYS = frozenset(("type", "schema_version", "sequence", "payload"))
_ERROR_FRAME_KEYS = frozenset(("type", "schema_version", "sequence", "category"))


class PlanningIpcError(ValueError):
    """A private planning frame is malformed, stale, or out of context."""


def planning_request_id(attempt_id: str, sequence: int) -> str:
    if not isinstance(sequence, int) or sequence < 0:
        raise PlanningIpcError("planning sequence is invalid")
    try:
        return str(uuid.uuid5(uuid.UUID(attempt_id), "fixture-planning-%d" % sequence))
    except (TypeError, ValueError):
        raise PlanningIpcError("attempt identity is invalid") from None


def encode_frame(frame: Mapping[str, Any]) -> str:
    try:
        encoded = json.dumps(frame, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    except (TypeError, ValueError):
        raise PlanningIpcError("IPC frame is not JSON") from None
    if len(encoded.encode("utf-8")) > MAX_IPC_MESSAGE_BYTES:
        raise PlanningIpcError("IPC frame exceeds limit")
    return encoded + "\n"


def decode_frame(raw: Any, expected_type: str) -> Mapping[str, Any]:
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > MAX_IPC_MESSAGE_BYTES:
        raise PlanningIpcError("IPC frame exceeds limit")
    try:
        frame = json.loads(raw)
    except (TypeError, ValueError, json.JSONDecodeError):
        raise PlanningIpcError("IPC frame is malformed") from None
    keys = _ERROR_FRAME_KEYS if expected_type == "planning_error" else (_REQUEST_FRAME_KEYS if expected_type == "planning_request" else _RESPONSE_FRAME_KEYS)
    if not isinstance(frame, dict) or frozenset(frame) != keys or frame.get("type") != expected_type or frame.get("schema_version") != IPC_SCHEMA_VERSION:
        raise PlanningIpcError("IPC frame is invalid")
    if not isinstance(frame.get("sequence"), int) or frame["sequence"] < 0:
        raise PlanningIpcError("IPC sequence is invalid")
    return frame


def validate_child_request(payload: Any, base: FixtureAgentRequest, model_call_budget: int, sequence: int) -> PlanningRequest:
    if not isinstance(model_call_budget, int) or not 1 <= model_call_budget <= MAX_MODEL_CALLS:
        raise PlanningIpcError("model-call budget is invalid")
    try:
        request = PlanningRequest.from_dict(payload)
    except PlanningContractError as error:
        raise PlanningIpcError("child planning request is invalid") from error
    expected = (
        base.project_id, base.execution_job_id, base.execution_attempt_id,
        base.browser_target_version_id, base.test_definition_version_id,
    )
    actual = (
        request.project_id, request.execution_job_id, request.execution_attempt_id,
        request.browser_target_version_id, request.test_definition_version_id,
    )
    if actual != expected or request.scenario_id != base.scenario_id:
        raise PlanningIpcError("child planning identity does not match parent context")
    if request.planning_request_id != planning_request_id(base.execution_attempt_id, sequence):
        raise PlanningIpcError("child planning request is stale or unsolicited")
    if request.step_index != sequence or request.model_call_budget != model_call_budget or request.remaining_model_calls != model_call_budget - sequence:
        raise PlanningIpcError("child planning budget is invalid")
    return request


def make_response_frame(sequence: int, response: PlanningResponse, request: PlanningRequest) -> str:
    return encode_frame({"type": "planning_response", "schema_version": IPC_SCHEMA_VERSION,
                         "sequence": sequence, "payload": response.to_dict(request)})


def make_error_frame(sequence: int, category: str) -> str:
    if category not in {"timeout", "rate_limited", "unavailable", "invalid_response", "budget_exhausted", "interrupted", "authentication_failed", "configuration_failed"}:
        category = "unavailable"
    return encode_frame({"type": "planning_error", "schema_version": IPC_SCHEMA_VERSION,
                         "sequence": sequence, "category": category})


def parse_parent_reply(raw: Any, request: PlanningRequest, sequence: int) -> Tuple[str, Any]:
    try:
        frame = decode_frame(raw, "planning_response")
        if frame["sequence"] != sequence:
            raise PlanningIpcError("parent response is stale")
        return "response", PlanningResponse.from_dict(frame["payload"], request)
    except PlanningIpcError:
        try:
            frame = decode_frame(raw, "planning_error")
        except PlanningIpcError:
            raise
        if frame["sequence"] != sequence:
            raise PlanningIpcError("parent response is stale")
        return "error", frame["category"]
