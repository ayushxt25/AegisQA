"""Strict parent-side fixture planning contracts and deterministic fake provider."""
from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass
from typing import Any, Mapping, Protocol, Sequence, Tuple

from agent_runtime.actions import ActionKind, ActionPolicy, BrowserAction, validate_action
from backend.agent_contracts import (
    AgentContractError,
    FIXTURE_IDENTITY,
    FIXTURE_ORIGIN,
    FIXTURE_URL,
    MAX_ACTIONS,
    SCENARIOS,
)


PLANNING_SCHEMA_VERSION = "1.0"
MAX_MESSAGE_BYTES = 8192
MAX_OBJECTIVE_LENGTH = 128
MAX_MODEL_CALLS = 3
MAX_OUTPUT_TOKENS = 128
MAX_INPUT_TOKENS = 4096
_REQUEST_KEYS = frozenset((
    "type", "schema_version", "planning_request_id", "project_id",
    "execution_job_id", "execution_attempt_id", "browser_target_version_id",
    "test_definition_version_id", "fixture_identity", "allowed_origin",
    "scenario_id", "objective", "step_index", "observation", "recent_actions",
    "action_budget", "remaining_action_budget", "model_call_budget",
    "remaining_model_calls", "remaining_deadline_ms",
))
_RESPONSE_KEYS = frozenset((
    "type", "schema_version", "planning_request_id", "project_id",
    "execution_job_id", "execution_attempt_id", "step_index", "proposal",
))
_PROPOSAL_KEYS = frozenset(("kind", "target", "value"))
_OBSERVATION_KEYS = frozenset(("current_url_approved", "permitted_elements"))
_ELEMENT_KEYS = frozenset(("tag", "selector", "visible", "enabled"))
_ACTION_KEYS = frozenset(("kind", "outcome"))
_OUTCOMES = frozenset(("executed", "rejected", "failed", "finish_requested"))
_OBJECTIVES = {
    "fixture_increment_v1": "increment_counter_once",
    "fixture_assertion_failure_v1": "verify_controlled_failed_assertion",
    "fixture_timeout_v1": "verify_controlled_timeout",
}
_SAFE_IDENTIFIER = re.compile(r"^[a-z][a-z0-9_.-]{0,63}$")


class PlanningContractError(AgentContractError):
    """A planning payload is not part of the bounded fixture protocol."""


class PlanningProviderError(RuntimeError):
    """Safe provider failure category only; no provider text is retained."""

    def __init__(self, category: str, http_status: Any = None, provider_code: Any = None, before_response: Any = None, field_path: Any = None, reason_code: Any = None) -> None:
        if category not in {"timeout", "rate_limited", "unavailable", "invalid_response", "budget_exhausted", "interrupted", "authentication_failed", "configuration_failed"}:
            category = "unavailable"
        self.category = category
        self.http_status = http_status if isinstance(http_status, int) and not isinstance(http_status, bool) and 100 <= http_status <= 599 else None
        self.provider_code = provider_code if isinstance(provider_code, str) and bool(re.fullmatch(r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$", provider_code)) else None
        self.before_response = before_response if isinstance(before_response, bool) else None
        self.field_path = field_path if isinstance(field_path, str) and bool(re.fullmatch(r"^[A-Za-z][A-Za-z0-9_.\[\]-]{0,127}$", field_path)) else None
        self.reason_code = reason_code if isinstance(reason_code, str) and bool(re.fullmatch(r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$", reason_code)) else None
        super().__init__(category)

    def safe_metadata(self) -> dict:
        return {
            "http_status": self.http_status,
            "provider_code": self.provider_code,
            "before_response": self.before_response,
            "field_path": self.field_path,
            "reason_code": self.reason_code,
        }


class PlanningProvider(Protocol):
    provider_identifier: str
    model_identifier: str
    configuration_identifier: str

    def plan(self, request: "PlanningRequest") -> "ProviderReply":
        """Return one untrusted, structured proposal or a safe provider error."""


def _exact_object(value: Any, keys: frozenset, name: str) -> Mapping[str, Any]:
    if not isinstance(value, dict) or frozenset(value) != keys:
        raise PlanningContractError(name + " has unsupported or missing fields")
    try:
        encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError):
        raise PlanningContractError(name + " must be JSON-compatible") from None
    if len(encoded) > MAX_MESSAGE_BYTES:
        raise PlanningContractError(name + " exceeds the message limit")
    return value


def _uuid(value: Any, name: str) -> str:
    if not isinstance(value, str):
        raise PlanningContractError(name + " must be a canonical UUID")
    try:
        parsed = uuid.UUID(value)
    except (TypeError, ValueError):
        raise PlanningContractError(name + " must be a canonical UUID") from None
    if str(parsed) != value:
        raise PlanningContractError(name + " must be a canonical UUID")
    return value


def _bounded_int(value: Any, name: str, lower: int, upper: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not lower <= value <= upper:
        raise PlanningContractError(name + " is outside the permitted range")
    return value


@dataclass(frozen=True)
class PlanningRequest:
    planning_request_id: str
    project_id: str
    execution_job_id: str
    execution_attempt_id: str
    browser_target_version_id: str
    test_definition_version_id: str
    scenario_id: str
    objective: str
    step_index: int
    observation: Mapping[str, Any]
    recent_actions: Tuple[Mapping[str, str], ...]
    action_budget: int
    remaining_action_budget: int
    model_call_budget: int
    remaining_model_calls: int
    remaining_deadline_ms: int

    @classmethod
    def from_dict(cls, payload: Any) -> "PlanningRequest":
        value = _exact_object(payload, _REQUEST_KEYS, "planning request")
        if value["type"] != "planning_request" or value["schema_version"] != PLANNING_SCHEMA_VERSION:
            raise PlanningContractError("planning request version is invalid")
        if value["fixture_identity"] != FIXTURE_IDENTITY or value["allowed_origin"] != FIXTURE_ORIGIN:
            raise PlanningContractError("planning request fixture binding is invalid")
        scenario = value["scenario_id"]
        if scenario not in SCENARIOS or value["objective"] != _OBJECTIVES.get(scenario):
            raise PlanningContractError("planning objective is not fixture-authorized")
        if not isinstance(value["objective"], str) or len(value["objective"]) > MAX_OBJECTIVE_LENGTH:
            raise PlanningContractError("planning objective is invalid")
        step = _bounded_int(value["step_index"], "step index", 0, MAX_ACTIONS - 1)
        action_budget = _bounded_int(value["action_budget"], "action budget", 1, MAX_ACTIONS)
        if step >= action_budget:
            raise PlanningContractError("planning step exceeds action budget")
        remaining_actions = _bounded_int(value["remaining_action_budget"], "remaining action budget", 0, action_budget)
        call_budget = _bounded_int(value["model_call_budget"], "model call budget", 1, MAX_MODEL_CALLS)
        remaining_calls = _bounded_int(value["remaining_model_calls"], "remaining model call budget", 0, call_budget)
        deadline = _bounded_int(value["remaining_deadline_ms"], "remaining deadline", 1, 30000)
        observation = _parse_observation(value["observation"])
        actions = _parse_actions(value["recent_actions"])
        if step != len(actions) or remaining_actions != action_budget - len(actions):
            raise PlanningContractError("planning step state is inconsistent")
        return cls(
            _uuid(value["planning_request_id"], "planning request ID"),
            *(_uuid(value[key], key) for key in ("project_id", "execution_job_id", "execution_attempt_id", "browser_target_version_id", "test_definition_version_id")),
            scenario, value["objective"], step, observation, actions, action_budget,
            remaining_actions, call_budget, remaining_calls, deadline,
        )

    def to_dict(self) -> dict:
        return {
            "type": "planning_request", "schema_version": PLANNING_SCHEMA_VERSION,
            "planning_request_id": self.planning_request_id, "project_id": self.project_id,
            "execution_job_id": self.execution_job_id, "execution_attempt_id": self.execution_attempt_id,
            "browser_target_version_id": self.browser_target_version_id,
            "test_definition_version_id": self.test_definition_version_id,
            "fixture_identity": FIXTURE_IDENTITY, "allowed_origin": FIXTURE_ORIGIN,
            "scenario_id": self.scenario_id, "objective": self.objective,
            "step_index": self.step_index, "observation": {
                "current_url_approved": self.observation["current_url_approved"],
                "permitted_elements": [dict(element) for element in self.observation["permitted_elements"]],
            },
            "recent_actions": [dict(action) for action in self.recent_actions],
            "action_budget": self.action_budget, "remaining_action_budget": self.remaining_action_budget,
            "model_call_budget": self.model_call_budget, "remaining_model_calls": self.remaining_model_calls,
            "remaining_deadline_ms": self.remaining_deadline_ms,
        }


def _parse_observation(value: Any) -> Mapping[str, Any]:
    source = _exact_object(value, _OBSERVATION_KEYS, "planning observation")
    if not isinstance(source["current_url_approved"], bool) or not isinstance(source["permitted_elements"], list):
        raise PlanningContractError("planning observation is invalid")
    if len(source["permitted_elements"]) > 10:
        raise PlanningContractError("planning observation exceeds element limit")
    elements = []
    for item in source["permitted_elements"]:
        element = _exact_object(item, _ELEMENT_KEYS, "planning element")
        if element["tag"] != "button" or element["selector"] != "#increment":
            raise PlanningContractError("planning element is not fixture-authorized")
        if not isinstance(element["visible"], bool) or not isinstance(element["enabled"], bool):
            raise PlanningContractError("planning element state is invalid")
        elements.append({"tag": "button", "selector": "#increment", "visible": element["visible"], "enabled": element["enabled"]})
    return {"current_url_approved": source["current_url_approved"], "permitted_elements": tuple(elements)}


def _parse_actions(value: Any) -> Tuple[Mapping[str, str], ...]:
    if not isinstance(value, list) or len(value) > 3:
        raise PlanningContractError("planning action history is invalid")
    actions = []
    for item in value:
        action = _exact_object(item, _ACTION_KEYS, "planning action history")
        if action["kind"] not in {ActionKind.NAVIGATE.value, ActionKind.CLICK.value, ActionKind.FINISH.value} or action["outcome"] not in _OUTCOMES:
            raise PlanningContractError("planning action history is invalid")
        actions.append({"kind": action["kind"], "outcome": action["outcome"]})
    return tuple(actions)


@dataclass(frozen=True)
class PlanningResponse:
    action: BrowserAction

    @classmethod
    def from_dict(cls, payload: Any, request: PlanningRequest) -> "PlanningResponse":
        value = _exact_object(payload, _RESPONSE_KEYS, "planning response")
        if value["type"] != "planning_response" or value["schema_version"] != PLANNING_SCHEMA_VERSION:
            raise PlanningContractError("planning response version is invalid")
        for key in ("planning_request_id", "project_id", "execution_job_id", "execution_attempt_id", "step_index"):
            if value[key] != getattr(request, key):
                raise PlanningContractError("planning response identity does not match request")
        proposal = _exact_object(value["proposal"], _PROPOSAL_KEYS, "planning proposal")
        try:
            action = BrowserAction(ActionKind(proposal["kind"]), proposal["target"], proposal["value"])
        except (TypeError, ValueError):
            raise PlanningContractError("planning action is unsupported") from None
        try:
            validate_action(action, _fixture_policy())
        except Exception as error:
            raise PlanningContractError("planning action is not fixture-authorized") from error
        return cls(action)

    def to_dict(self, request: PlanningRequest) -> dict:
        return {
            "type": "planning_response", "schema_version": PLANNING_SCHEMA_VERSION,
            "planning_request_id": request.planning_request_id, "project_id": request.project_id,
            "execution_job_id": request.execution_job_id, "execution_attempt_id": request.execution_attempt_id,
            "step_index": request.step_index,
            "proposal": {"kind": self.action.kind.value, "target": self.action.target, "value": self.action.value},
        }


def _fixture_policy() -> ActionPolicy:
    return ActionPolicy({FIXTURE_URL}, {"#increment"}, set(), set())


@dataclass(frozen=True)
class ProviderReply:
    payload: Any
    input_tokens: Any = None
    output_tokens: Any = None


@dataclass(frozen=True)
class PlanningProvenance:
    provider_identifier: str
    model_identifier: str
    configuration_identifier: str
    planning_request_id: str
    execution_attempt_id: str
    step_index: int
    latency_ms: int
    input_tokens: Any = None
    output_tokens: Any = None

    def to_dict(self) -> dict:
        return {
            "provider_identifier": self.provider_identifier, "model_identifier": self.model_identifier,
            "configuration_identifier": self.configuration_identifier,
            "planning_request_id": self.planning_request_id,
            "execution_attempt_id": self.execution_attempt_id, "step_index": self.step_index,
            "latency_ms": self.latency_ms, "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
        }


@dataclass(frozen=True)
class PlanningDecision:
    action: BrowserAction
    provenance: PlanningProvenance


class PlanningBroker:
    """Applies one provider-independent, strict validation path to every proposal."""

    def __init__(self, provider: PlanningProvider) -> None:
        self.provider = provider

    def propose(self, request: PlanningRequest) -> PlanningDecision:
        request = PlanningRequest.from_dict(request.to_dict())
        if request.remaining_model_calls < 1:
            raise PlanningProviderError("budget_exhausted")
        started = time.monotonic()
        try:
            reply = self.provider.plan(request)
        except PlanningProviderError:
            raise
        except Exception:
            raise PlanningProviderError("unavailable") from None
        elapsed = min(int((time.monotonic() - started) * 1000), request.remaining_deadline_ms)
        if not isinstance(reply, ProviderReply):
            raise PlanningProviderError("invalid_response")
        try:
            response = PlanningResponse.from_dict(reply.payload, request)
            input_tokens = _token_count(reply.input_tokens, "input")
            output_tokens = _token_count(reply.output_tokens, "output")
            provider_id = _safe_identifier(self.provider.provider_identifier)
            model_id = _safe_identifier(self.provider.model_identifier)
            config_id = _safe_identifier(self.provider.configuration_identifier)
        except PlanningContractError:
            raise PlanningProviderError("invalid_response") from None
        provenance = PlanningProvenance(provider_id, model_id, config_id, request.planning_request_id,
                                        request.execution_attempt_id, request.step_index, elapsed,
                                        input_tokens, output_tokens)
        return PlanningDecision(response.action, provenance)


def _token_count(value: Any, name: str) -> Any:
    if value is None:
        return None
    maximum = MAX_INPUT_TOKENS if name == "input" else MAX_OUTPUT_TOKENS
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= maximum:
        raise PlanningContractError("token usage is invalid")
    return value


def _safe_identifier(value: Any) -> str:
    if not isinstance(value, str) or not _SAFE_IDENTIFIER.fullmatch(value):
        raise PlanningContractError("provider identifier is invalid")
    return value


class FakePlanningProvider:
    """Deterministic scripted provider for tests; it shares broker validation."""

    provider_identifier = "fake_provider"
    model_identifier = "fake_model_v1"
    configuration_identifier = "fake_config_v1"

    def __init__(self, script: Sequence[Any]) -> None:
        self._script = tuple(script)
        self.calls = 0

    def plan(self, request: PlanningRequest) -> ProviderReply:
        if self.calls >= len(self._script):
            raise PlanningProviderError("unavailable")
        outcome = self._script[self.calls]
        self.calls += 1
        if callable(outcome):
            outcome = outcome(request)
        if isinstance(outcome, PlanningProviderError):
            raise outcome
        if isinstance(outcome, ProviderReply):
            return outcome
        return ProviderReply(outcome)
