from __future__ import annotations

import unittest
import uuid

from backend.agent_contracts import FIXTURE_ORIGIN, FIXTURE_URL, FixtureAgentRequest
from backend.planning_ipc import PlanningIpcError, decode_frame, encode_frame, planning_request_id, validate_child_request


def base_request():
    ids = [str(uuid.uuid4()) for _ in range(5)]
    return FixtureAgentRequest.from_dict({
        "schema_version": "1.0", "project_id": ids[0], "execution_job_id": ids[1],
        "execution_attempt_id": ids[2], "browser_target_version_id": ids[3],
        "test_definition_version_id": ids[4], "fixture_identity": "aegisqa-controlled-fixture",
        "allowed_origin": FIXTURE_ORIGIN, "scenario_id": "fixture_increment_v1",
        "action_budget": 3, "model_call_budget": 0, "deadline_ms": 30000,
        "action_policy": {"allowed_urls": [FIXTURE_URL], "allowed_click_targets": ["#increment"],
                          "allowed_fill_targets": [], "allowed_inspect_targets": []},
    })


def child_payload(base, sequence=0):
    return {
        "type": "planning_request", "schema_version": "1.0",
        "planning_request_id": planning_request_id(base.execution_attempt_id, sequence),
        "project_id": base.project_id, "execution_job_id": base.execution_job_id,
        "execution_attempt_id": base.execution_attempt_id,
        "browser_target_version_id": base.browser_target_version_id,
        "test_definition_version_id": base.test_definition_version_id,
        "fixture_identity": "aegisqa-controlled-fixture", "allowed_origin": FIXTURE_ORIGIN,
        "scenario_id": base.scenario_id, "objective": "increment_counter_once", "step_index": sequence,
        "observation": {"current_url_approved": sequence > 0, "permitted_elements": []},
        "recent_actions": [], "action_budget": 3, "remaining_action_budget": 3,
        "model_call_budget": 3, "remaining_model_calls": 3 - sequence,
        "remaining_deadline_ms": 1000,
    }


class PlanningIpcTest(unittest.TestCase):
    def test_framing_and_parent_context_binding(self):
        base = base_request(); payload = child_payload(base)
        frame = {"type": "planning_request", "schema_version": "1.0", "sequence": 0, "payload": payload}
        decoded = decode_frame(encode_frame(frame).strip(), "planning_request")
        self.assertEqual(base.execution_attempt_id, validate_child_request(decoded["payload"], base, 3, 0).execution_attempt_id)

    def test_stale_cross_attempt_and_oversized_frames_fail_closed(self):
        base = base_request()
        for mutate in (
            lambda value: value.update(planning_request_id=str(uuid.uuid4())),
            lambda value: value.update(execution_attempt_id=str(uuid.uuid4())),
            lambda value: value.update(allowed_origin="https://example.com"),
        ):
            payload = child_payload(base); mutate(payload)
            with self.assertRaises(PlanningIpcError):
                validate_child_request(payload, base, 3, 0)
        with self.assertRaises(PlanningIpcError):
            decode_frame("x" * 12289, "planning_request")
