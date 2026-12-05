"""Focused HTTP contracts for definition history and persisted findings."""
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


class _Definitions:
    def __init__(self):
        self.project_id, self.definition_id, self.version_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        now = datetime.now(timezone.utc)
        self.definition_record = SimpleNamespace(id=self.definition_id, name="smoke", status="active", created_at=now)
        self.version = SimpleNamespace(id=self.version_id, test_definition_id=self.definition_id, version=1, objective="verify result", action_policy={"allowed_urls": []}, assertion_contract={"kind": "text_equals"})
        self.target = SimpleNamespace(id=uuid.uuid4(), name="fixture", status="active", created_at=now)
        self.target_version = SimpleNamespace(id=uuid.uuid4(), version=1, origin="https://test.example", path_prefixes=["/qa"], approval_state="approved")

    def _scope(self, project_id, definition_id=None):
        if project_id != str(self.project_id) or (definition_id is not None and definition_id != str(self.definition_id)):
            raise SafeApiError(404, "not_found", "Resource not found.")

    def list_definitions(self, actor, project_id, after, limit):
        del actor, after, limit; self._scope(project_id); return [self.definition_record], None
    def list_targets(self, actor, project_id, after, limit):
        del actor, after, limit; self._scope(project_id); return [(self.target, self.target_version)], None
    def definition(self, actor, project_id, definition_id):
        del actor; self._scope(project_id, definition_id); return self.definition_record, self.version
    def definition_versions(self, actor, project_id, definition_id, after_version, limit):
        del actor, after_version, limit; self._scope(project_id, definition_id); return [self.version], None


class _Findings:
    def __init__(self, project_id):
        self.project_id, self.job_id, self.attempt_id = project_id, uuid.uuid4(), uuid.uuid4()
        now = datetime.now(timezone.utc)
        self.finding = SimpleNamespace(classifier_version="p0.4b.2-deterministic", category="insufficient_evidence", confidence="hypothesis", applied_rule_id="R06", evidence_references=[{"evidence_id": "run:000001", "content_digest": "a" * 64}], missing_evidence=["trusted assertion contract"], created_at=now)
        self.filters = None

    def findings(self, actor, project_id, after, limit, category, execution_status, created_from, created_to):
        del actor, after, limit, created_from, created_to
        if project_id != str(self.project_id): raise SafeApiError(404, "not_found", "Resource not found.")
        self.filters = (category, execution_status)
        job = SimpleNamespace(id=self.job_id, status="failed")
        attempt = SimpleNamespace(id=self.attempt_id, status="failed")
        return [(self.finding, job, attempt)], None


class DefinitionFindingsApiTest(unittest.TestCase):
    def setUp(self):
        self.definitions = _Definitions()
        self.findings = _Findings(self.definitions.project_id)
        self.app = create_app(settings=BackendSettings(environment="test"))
        self.app.state.target_contract_service = self.definitions
        self.app.state.execution_service = self.findings
        self.app.dependency_overrides[get_current_user] = lambda: User(id=uuid.uuid4(), identity_subject="test", email="test@example.test", display_name="Test", status="active")

    def test_targets_can_be_discovered_with_project_scope(self):
        with TestClient(self.app) as client:
            response = client.get(f"/v1/projects/{self.definitions.project_id}/targets?limit=1")
            denied = client.get(f"/v1/projects/{uuid.uuid4()}/targets")
        self.assertEqual(200, response.status_code)
        self.assertEqual("approved", response.json()["items"][0]["latest_version"]["approval_state"])
        self.assertEqual(str(self.definitions.target_version.id), response.json()["items"][0]["latest_version"]["id"])
        self.assertIsNone(response.json()["next_cursor"])
        self.assertEqual(404, denied.status_code)

    def test_definition_list_detail_and_versions_are_project_scoped(self):
        base = f"/v1/projects/{self.definitions.project_id}/test-definitions"
        with TestClient(self.app) as client:
            listing = client.get(base)
            detail = client.get(f"{base}/{self.definitions.definition_id}")
            versions = client.get(f"{base}/{self.definitions.definition_id}/versions?limit=1")
            denied = client.get(f"/v1/projects/{uuid.uuid4()}/test-definitions/{self.definitions.definition_id}")
        self.assertEqual("smoke", listing.json()["items"][0]["name"])
        self.assertEqual(1, detail.json()["latest_version"]["version"])
        self.assertEqual(str(self.definitions.version_id), versions.json()["items"][0]["id"])
        self.assertEqual((404, "not_found"), (denied.status_code, denied.json()["error"]["code"]))

    def test_findings_are_filtered_and_linked_without_raw_execution_data(self):
        with TestClient(self.app) as client:
            response = client.get(f"/v1/projects/{self.definitions.project_id}/findings?classification=insufficient_evidence&execution_status=failed")
        self.assertEqual(200, response.status_code)
        self.assertEqual(("insufficient_evidence", "failed"), self.findings.filters)
        item = response.json()["items"][0]
        self.assertEqual(str(self.findings.job_id), item["execution_job_id"])
        self.assertEqual(str(self.findings.attempt_id), item["execution_attempt_id"])
        self.assertEqual("run:000001", item["evidence_references"][0]["evidence_id"])
        self.assertNotIn("request_snapshot", item)
        self.assertNotIn("provider_response", item)
