"""D3.1 public-request provider-selection guards."""
from __future__ import annotations

import unittest

from backend.errors import SafeApiError
from backend.executions import ExecutionService, _normalize_request


class DurableGeminiModeSecurityTest(unittest.TestCase):
    def test_public_request_cannot_select_durable_gemini_or_provider_fields(self):
        base = {"schema_version": "1.0.0", "deadline_seconds": 30, "orchestration": {}}
        requests = [
            {**base, "orchestration": {"mode": "controlled_fixture_durable_gemini", "scenario_id": "fixture_increment_v1"}},
            {**base, "orchestration": {"mode": "controlled_fixture_brokered_agent", "scenario_id": "fixture_increment_v1", "provider": "gemini"}},
            {**base, "orchestration": {"mode": "controlled_fixture_brokered_agent", "scenario_id": "fixture_increment_v1", "response_mode": "validated_text_json"}},
            {**base, "provider": "gemini"},
        ]
        service = ExecutionService(None)
        for request in requests:
            with self.subTest(request=request):
                with self.assertRaises(SafeApiError) as context:
                    service.submit(None, "project", "key", request)
                self.assertEqual((422, "validation_error"), (context.exception.status_code, context.exception.code))

    def test_existing_fake_broker_mode_remains_unchanged(self):
        request = _normalize_request({
            "schema_version": "1.0.0", "deadline_seconds": 30,
            "orchestration": {"mode": "controlled_fixture_brokered_agent", "scenario_id": "fixture_increment_v1"},
        })
        self.assertEqual("controlled_fixture_brokered_agent", request["orchestration"]["mode"])


if __name__ == "__main__":
    unittest.main()
