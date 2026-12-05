"""Focused HTTP-contract tests for project-scoped execution read APIs."""
from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
import unittest
import uuid

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.auth import get_current_user
from backend.config import BackendSettings
from backend.errors import SafeApiError
from backend.models import User


class _HistoryService:
    def __init__(self):
        self.project_id = uuid.uuid4()
        self.job_id = uuid.uuid4()
        self.attempt_id = uuid.uuid4()
        self.retry_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        self.job = SimpleNamespace(id=self.job_id, status="failed", created_at=now, deadline_at=now, cancel_requested_at=None, retry_of_execution_job_id=None)
        self.attempt = SimpleNamespace(id=self.attempt_id, status="failed", attempt_number=1, started_at=now, finished_at=now, terminal_outcome="fixture_assertion_failed")
        self.evidence = SimpleNamespace(evidence_id="run:000001", source="execution_log", producing_component="assertion", captured_at=now, content_digest="a" * 64, observed_facts={"status": "assertion_failed"})
        self.classification_value = SimpleNamespace(classifier_version="1.0", category="insufficient_evidence", confidence="hypothesis", applied_rule_id="R06", evidence_references=[], missing_evidence=["trusted assertion contract"], created_at=now)
        self.history_call = None

    def _assert_scope(self, project_id, job_id, attempt_id=None):
        if project_id != str(self.project_id) or job_id != str(self.job_id) or (attempt_id is not None and attempt_id != str(self.attempt_id)):
            raise SafeApiError(404, "not_found", "Resource not found.")

    def history(self, actor, project_id, after, limit, status, retry_of):
        del actor, after, limit
        self.history_call = (project_id, status, retry_of)
        if project_id != str(self.project_id):
            raise SafeApiError(404, "not_found", "Resource not found.")
        return [(self.job, self.attempt)], None

    def detail(self, actor, project_id, job_id):
        del actor; self._assert_scope(project_id, job_id); return self.job, self.attempt, []
    def retry_lineage(self, actor, project_id, job_id):
        del actor; self._assert_scope(project_id, job_id); return None, [self.retry_id]
    def evidence(self, actor, project_id, job_id, limit=50):
        del actor, limit; self._assert_scope(project_id, job_id); return [self.evidence]
    def classification(self, actor, project_id, job_id):
        del actor; self._assert_scope(project_id, job_id); return self.classification_value
    def attempt_detail(self, actor, project_id, job_id, attempt_id):
        del actor; self._assert_scope(project_id, job_id, attempt_id); return self.attempt
    def attempt_evidence(self, actor, project_id, job_id, attempt_id, after, limit):
        del actor, after, limit; self._assert_scope(project_id, job_id, attempt_id); return [self.evidence], None
    def attempt_classification(self, actor, project_id, job_id, attempt_id):
        del actor; self._assert_scope(project_id, job_id, attempt_id); return self.classification_value


class ExecutionHistoryApiTest(unittest.TestCase):
    def setUp(self):
        self.service = _HistoryService()
        self.app = create_app(settings=BackendSettings(environment="test"))
        self.app.state.execution_service = self.service
        self.app.dependency_overrides[get_current_user] = lambda: User(id=uuid.uuid4(), identity_subject="test", email="test@example.test", display_name="Test", status="active")

    def test_history_filters_and_attempt_summary_are_bounded(self):
        with TestClient(self.app) as client:
            response = client.get(f"/v1/projects/{self.service.project_id}/executions?status=failed&retry_of_job_id={self.service.retry_id}")
        self.assertEqual(200, response.status_code)
        self.assertEqual((str(self.service.project_id), "failed", str(self.service.retry_id)), self.service.history_call)
        item = response.json()["items"][0]
        self.assertEqual(str(self.service.attempt_id), item["attempt"]["id"])
        self.assertNotIn("lease_token", item)
        self.assertNotIn("request_snapshot", item)

    def test_attempt_evidence_classification_and_cross_project_denial(self):
        base = f"/v1/projects/{self.service.project_id}/executions/{self.service.job_id}/attempts/{self.service.attempt_id}"
        with TestClient(self.app) as client:
            detail = client.get(base)
            evidence = client.get(base + "/evidence?limit=1")
            classification = client.get(base + "/classification")
            denied = client.get(f"/v1/projects/{uuid.uuid4()}/executions/{self.service.job_id}/attempts/{self.service.attempt_id}")
        self.assertEqual(200, detail.status_code)
        self.assertEqual("fixture_assertion_failed", detail.json()["terminal_outcome"])
        self.assertEqual(200, evidence.status_code)
        self.assertEqual({"status": "assertion_failed"}, evidence.json()["items"][0]["observed_facts"])
        self.assertEqual("R06", classification.json()["classification"]["applied_rule_id"])
        self.assertEqual((404, "not_found"), (denied.status_code, denied.json()["error"]["code"]))
