"""D3.2 worker dispatch tests with a parent-side mocked Gemini provider."""
from __future__ import annotations

import types
import unittest
import uuid
from unittest.mock import Mock, patch

from backend.agent_contracts import FixtureAgentRequest
from backend.docker_sandbox import DockerExecutionInterrupted
from backend.executions import DURABLE_GEMINI_FIXTURE_MODE
from backend.gemini_provider import GeminiPlanningSettings, VALIDATED_TEXT_JSON_MODE
from backend.worker import ClaimedAttempt, ExecutionWorker


def _request():
    ids = [str(uuid.uuid4()) for _ in range(5)]
    return FixtureAgentRequest.from_dict({
        "schema_version": "1.0", "project_id": ids[0], "execution_job_id": ids[1], "execution_attempt_id": ids[2],
        "browser_target_version_id": ids[3], "test_definition_version_id": ids[4],
        "fixture_identity": "aegisqa-controlled-fixture", "allowed_origin": "http://aegisqa-controlled-fixture:8080",
        "scenario_id": "fixture_increment_v1", "action_budget": 3, "model_call_budget": 0, "deadline_ms": 30_000,
        "action_policy": {"allowed_urls": ["http://aegisqa-controlled-fixture:8080/browser"], "allowed_click_targets": ["#increment"], "allowed_fill_targets": [], "allowed_inspect_targets": []},
    })


class DurableGeminiWorkerTest(unittest.TestCase):
    def setUp(self):
        self.request = _request()
        self.claim = ClaimedAttempt(uuid.UUID(self.request.execution_attempt_id), uuid.UUID(self.request.execution_job_id), uuid.UUID(self.request.project_id), "lease")
        self.sandbox = Mock()
        self.worker = ExecutionWorker(
            object(), "worker-a", 30, fixture_sandbox=self.sandbox, fixture_image_id="sha256:" + "a" * 64,
            durable_gemini_settings=GeminiPlanningSettings("test-key", response_mode=VALIDATED_TEXT_JSON_MODE),
        )
        self.worker._fixture_agent_request = Mock(return_value=self.request)
        self.worker.heartbeat = Mock(return_value=True)
        self.worker.cancel_requested = Mock(return_value=False)
        self.worker.deadline_exceeded = Mock(return_value=False)
        self.worker.finalize_succeeded = Mock(return_value=True)
        self.worker.finalize_failed = Mock(return_value=True)
        self.worker.finalize_cancelled = Mock(return_value=True)
        self.worker.finalize_timed_out = Mock(return_value=True)
        self.worker.finalize_agent_budget_exhausted = Mock(return_value=True)
        self.provider = types.SimpleNamespace(provider_identifier="google_genai", model_identifier="gemini-2.5-flash-lite", configuration_identifier="v1_validated_text_json_no_retry")
        self.provider_factory_patcher = patch("backend.worker.GeminiPlanningProvider.from_settings", return_value=self.provider)
        self.provider_factory = self.provider_factory_patcher.start()
        self.addCleanup(self.provider_factory_patcher.stop)

    def test_success_uses_parent_provider_and_existing_broker_path(self):
        provenance = {
            "provider_identifier": "google_genai", "model_identifier": "gemini-2.5-flash-lite",
            "configuration_identifier": "v1_validated_text_json_no_retry",
            "planning_request_id": str(uuid.uuid4()), "execution_attempt_id": self.request.execution_attempt_id,
            "step_index": 0, "latency_ms": 1, "input_tokens": 1, "output_tokens": 1,
        }
        self.sandbox.run_brokered_agent_fixture.return_value = types.SimpleNamespace(payload={"completion": "assertion_passed", "assertion_verified": True, "actions": [], "observation_summary": {}, "planning_provenance": [provenance]})
        self.worker._process_fixture_durable_gemini_agent(self.claim)
        self.provider_factory.assert_called_once()
        self.assertIs(self.sandbox.run_brokered_agent_fixture.call_args.args[3].provider, self.provider)
        self.worker.finalize_succeeded.assert_called_once()
        self.worker.finalize_failed.assert_not_called()
        evidence = self.worker.finalize_succeeded.call_args.args[1]
        persisted = [record for record in evidence if record.producing_component == "parent.planning_broker"]
        self.assertEqual(1, len(persisted))
        self.assertEqual("google_genai", persisted[0].observed_facts["provider_identifier"])
        self.assertEqual("gemini-2.5-flash-lite", persisted[0].observed_facts["model_identifier"])

    def test_provider_failure_is_finalized_without_fallback(self):
        self.sandbox.run_brokered_agent_fixture.return_value = types.SimpleNamespace(payload={
            "completion": "automation_failed", "assertion_verified": False, "actions": [],
            "observation_summary": {}, "planning_provenance": [],
            "planning_failure_category": "invalid_response",
            "planning_failure_metadata": {"http_status": 400, "provider_code": "INVALID_ARGUMENT", "raw": "must-not-persist"},
        })
        self.worker._process_fixture_durable_gemini_agent(self.claim)
        self.worker.finalize_failed.assert_called_once()
        self.assertEqual("fixture_provider_failed", self.worker.finalize_failed.call_args.args[1])
        evidence = self.worker.finalize_failed.call_args.args[2]
        failure = next(record for record in evidence if record.observed_facts.get("status") == "provider_failure")
        self.assertEqual({
            "status": "provider_failure", "error": "provider_error", "http_status": 400,
            "provider_identifier": "google_genai", "model_identifier": "gemini-2.5-flash-lite",
            "configuration_identifier": "v1_validated_text_json_no_retry",
        }, failure.observed_facts)

    def test_provider_exception_persists_only_parent_known_failure_provenance(self):
        self.sandbox.run_brokered_agent_fixture.side_effect = RuntimeError("provider diagnostic must not persist")
        self.worker._process_fixture_durable_gemini_agent(self.claim)
        self.worker.finalize_failed.assert_called_once()
        self.assertEqual("fixture_provider_failed", self.worker.finalize_failed.call_args.args[1])
        evidence = self.worker.finalize_failed.call_args.args[2]
        failure = next(record for record in evidence if record.observed_facts.get("status") == "provider_failure")
        self.assertEqual({
            "status": "provider_failure", "error": "unavailable",
            "provider_identifier": "google_genai", "model_identifier": "gemini-2.5-flash-lite",
            "configuration_identifier": "v1_validated_text_json_no_retry",
        }, failure.observed_facts)

    def test_cancellation_lease_loss_and_stale_finalization_do_not_create_success(self):
        self.sandbox.run_brokered_agent_fixture.side_effect = DockerExecutionInterrupted("cancelled")
        self.worker._process_fixture_durable_gemini_agent(self.claim)
        self.worker.finalize_cancelled.assert_called_once()
        self.sandbox.run_brokered_agent_fixture.side_effect = DockerExecutionInterrupted("lease_lost")
        self.worker._process_fixture_durable_gemini_agent(self.claim)
        self.assertEqual(1, self.worker.finalize_cancelled.call_count)
        self.assertFalse(self.worker.finalize_succeeded.called)
        self.sandbox.run_brokered_agent_fixture.side_effect = None
        self.sandbox.run_brokered_agent_fixture.return_value = types.SimpleNamespace(payload={"completion": "assertion_passed", "assertion_verified": True, "actions": [], "observation_summary": {}, "planning_provenance": []})
        self.worker.finalize_succeeded.return_value = False  # fenced stale finalization
        self.worker._process_fixture_durable_gemini_agent(self.claim)
        self.assertEqual(1, self.worker.finalize_succeeded.call_count)
        self.worker.finalize_failed.assert_not_called()


if __name__ == "__main__":
    unittest.main()
