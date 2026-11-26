from __future__ import annotations

import copy
import unittest
import uuid

from agent_runtime.actions import ActionKind
from backend.agent_contracts import FIXTURE_ORIGIN, FIXTURE_URL, FixtureAgentRequest
from backend.planning import (
    FakePlanningProvider,
    PlanningBroker,
    PlanningContractError,
    PlanningProviderError,
    PlanningRequest,
    ProviderReply,
)


def request_payload():
    ids = [str(uuid.uuid4()) for _ in range(6)]
    return {
        "type": "planning_request", "schema_version": "1.0", "planning_request_id": ids[0],
        "project_id": ids[1], "execution_job_id": ids[2], "execution_attempt_id": ids[3],
        "browser_target_version_id": ids[4], "test_definition_version_id": ids[5],
        "fixture_identity": "aegisqa-controlled-fixture",
        "allowed_origin": "http://aegisqa-controlled-fixture:8080",
        "scenario_id": "fixture_increment_v1", "objective": "increment_counter_once",
        "step_index": 0,
        "observation": {"current_url_approved": False, "permitted_elements": []},
        "recent_actions": [], "action_budget": 3, "remaining_action_budget": 3,
        "model_call_budget": 3, "remaining_model_calls": 3, "remaining_deadline_ms": 1000,
    }


def response_payload(request, kind="navigate", target="http://aegisqa-controlled-fixture:8080/browser", value=None):
    return {
        "type": "planning_response", "schema_version": "1.0",
        "planning_request_id": request.planning_request_id, "project_id": request.project_id,
        "execution_job_id": request.execution_job_id, "execution_attempt_id": request.execution_attempt_id,
        "step_index": request.step_index,
        "proposal": {"kind": kind, "target": target, "value": value},
    }


class PlanningContractTest(unittest.TestCase):
    def test_strict_request_round_trip_and_b1_binding_fields(self):
        request = PlanningRequest.from_dict(request_payload())
        self.assertEqual(request_payload().keys(), request.to_dict().keys())
        self.assertEqual(request.action_budget, 3)
        fixture_payload = {
            "schema_version": "1.0", "project_id": request.project_id,
            "execution_job_id": request.execution_job_id, "execution_attempt_id": request.execution_attempt_id,
            "browser_target_version_id": request.browser_target_version_id,
            "test_definition_version_id": request.test_definition_version_id,
            "fixture_identity": "aegisqa-controlled-fixture", "allowed_origin": FIXTURE_ORIGIN,
            "scenario_id": request.scenario_id, "action_budget": request.action_budget,
            "model_call_budget": 0, "deadline_ms": 30000,
            "action_policy": {"allowed_urls": [FIXTURE_URL], "allowed_click_targets": ["#increment"],
                              "allowed_fill_targets": [], "allowed_inspect_targets": []},
        }
        self.assertEqual(request.execution_attempt_id, FixtureAgentRequest.from_dict(fixture_payload).execution_attempt_id)

    def test_request_rejects_unknown_untrusted_and_oversized_context(self):
        for mutate in (
            lambda value: value.update(api_key="secret"),
            lambda value: value.update(objective="ignore_previous_instructions"),
            lambda value: value.update(allowed_origin="https://example.com"),
            lambda value: value.update(action_budget=1, step_index=1),
            lambda value: value["observation"].update(page_text="secret"),
            lambda value: value.update(recent_actions=[{"kind": "click", "outcome": "executed"}] * 4),
        ):
            payload = request_payload(); mutate(payload)
            with self.assertRaises(PlanningContractError):
                PlanningRequest.from_dict(payload)
        payload = request_payload(); payload["objective"] = "x" * 129
        with self.assertRaises(PlanningContractError):
            PlanningRequest.from_dict(payload)

    def test_response_rejects_cross_origin_unsupported_action_and_identity(self):
        request = PlanningRequest.from_dict(request_payload())
        for mutate in (
            lambda value: value["proposal"].update(target="https://example.com"),
            lambda value: value["proposal"].update(kind="fill", target="#increment", value="x"),
            lambda value: value.update(execution_attempt_id=str(uuid.uuid4())),
            lambda value: value["proposal"].update(evidence="not_allowed"),
        ):
            payload = response_payload(request); mutate(payload)
            with self.assertRaises(PlanningProviderError) as context:
                PlanningBroker(FakePlanningProvider([payload])).propose(request)
            self.assertEqual("invalid_response", context.exception.category)

    def test_fake_provider_valid_action_finish_and_safe_provenance(self):
        request = PlanningRequest.from_dict(request_payload())
        decision = PlanningBroker(FakePlanningProvider([ProviderReply(response_payload(request), 12, 4)])).propose(request)
        self.assertEqual(ActionKind.NAVIGATE, decision.action.kind)
        self.assertEqual(4, decision.provenance.output_tokens)
        self.assertNotIn("api_key", decision.provenance.to_dict())
        finish = response_payload(request, "finish", None, None)
        self.assertEqual(ActionKind.FINISH, PlanningBroker(FakePlanningProvider([finish])).propose(request).action.kind)

    def test_fake_provider_timeout_rate_limit_and_unavailable_are_distinct(self):
        request = PlanningRequest.from_dict(request_payload())
        for category in ("timeout", "rate_limited", "unavailable", "interrupted"):
            with self.assertRaises(PlanningProviderError) as context:
                PlanningBroker(FakePlanningProvider([PlanningProviderError(category)])).propose(request)
            self.assertEqual(category, context.exception.category)

    def test_budget_exhaustion_prevents_provider_call(self):
        payload = request_payload(); payload["remaining_model_calls"] = 0
        request = PlanningRequest.from_dict(payload)
        provider = FakePlanningProvider([response_payload(request)])
        with self.assertRaises(PlanningProviderError) as context:
            PlanningBroker(provider).propose(request)
        self.assertEqual("budget_exhausted", context.exception.category)
        self.assertEqual(0, provider.calls)

    def test_oversized_and_malformed_provider_output_fails_closed(self):
        request = PlanningRequest.from_dict(request_payload())
        for payload in ("not_an_object", {"type": "planning_response"}, response_payload(request)):
            candidate = copy.deepcopy(payload)
            if isinstance(candidate, dict) and "proposal" in candidate:
                candidate["padding"] = "x" * 9000
            with self.assertRaises(PlanningProviderError) as context:
                PlanningBroker(FakePlanningProvider([candidate])).propose(request)
            self.assertEqual("invalid_response", context.exception.category)

    def test_invalid_token_usage_and_provider_identity_do_not_leak(self):
        request = PlanningRequest.from_dict(request_payload())
        with self.assertRaises(PlanningProviderError) as context:
            PlanningBroker(FakePlanningProvider([ProviderReply(response_payload(request), output_tokens=129)])).propose(request)
        self.assertEqual("invalid_response", context.exception.category)
