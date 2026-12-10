import unittest
import uuid
from types import SimpleNamespace
from fastapi.testclient import TestClient
from backend.app import create_app
from backend.auth import get_current_user
from backend.config import BackendSettings
from backend.models import User

class RenameApiTest(unittest.TestCase):
    def test_validation_and_response(self):
        app = create_app(settings=BackendSettings(environment="test"))
        actor = User(id=uuid.uuid4(), identity_subject="test", email="test@example.test", display_name="Test", status="active")
        app.dependency_overrides[get_current_user] = lambda: actor
        project_id = uuid.uuid4()
        class Service:
            def rename(self, user, ident, name):
                assert user is actor and ident == str(project_id)
                return SimpleNamespace(id=project_id, name=name, slug="unchanged", status="active")
        app.state.project_service = Service()
        with TestClient(app) as client:
            url = f"/v1/projects/{project_id}"
            response = client.patch(url, json={"name": "  New name  "})
            self.assertEqual((200, "New name"), (response.status_code, response.json()["name"]))
            for body in ({"name": "  "}, {"name": "x" * 256}, {"name": "ok", "slug": "bad"}, {}):
                self.assertEqual(422, client.patch(url, json=body).status_code)
