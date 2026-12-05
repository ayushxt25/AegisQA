"""Project-scoped approved targets and immutable test contracts."""
import base64
from typing import Any, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from backend.auth import get_current_user
from backend.errors import SafeApiError
from backend.models import User

router = APIRouter(prefix="/v1", tags=["browser-contracts"])

class TargetInput(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    origin: str = Field(min_length=1, max_length=512)
    path_prefixes: list[str] = Field(min_length=1, max_length=20)
class DefinitionInput(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    objective: str = Field(min_length=1, max_length=1000)
    action_policy: dict[str, Any]
    assertion_contract: dict[str, Any]
class VersionInput(BaseModel):
    objective: str = Field(min_length=1, max_length=1000)
    action_policy: dict[str, Any]
    assertion_contract: dict[str, Any]
def _service(request): return request.app.state.target_contract_service
def _target(value): return {"id": str(value.id), "version": value.version, "origin": value.origin, "path_prefixes": value.path_prefixes, "approval_state": value.approval_state}
def _definition(value): return {"id": str(value.id), "definition_id": str(value.test_definition_id), "version": value.version, "objective": value.objective, "action_policy": value.action_policy, "assertion_contract": value.assertion_contract}
def _definition_summary(value, latest): return {"id": str(value.id), "name": value.name, "status": value.status, "created_at": value.created_at, "latest_version": None if latest is None else _definition(latest)}
def _cursor(value):
    if value is None: return None
    try: return str(UUID(base64.urlsafe_b64decode(value + "==").decode()))
    except Exception: raise SafeApiError(422, "validation_error", "Request validation failed.") from None
def _encode(value): return None if value is None else base64.urlsafe_b64encode(value.encode()).decode().rstrip("=")
def _version_cursor(value):
    if value is None: return None
    try:
        decoded = base64.urlsafe_b64decode(value + "==").decode()
        parsed = int(decoded)
        if parsed < 1: raise ValueError
        return parsed
    except Exception: raise SafeApiError(422, "validation_error", "Request validation failed.") from None
def _encode_version(value): return None if value is None else base64.urlsafe_b64encode(str(value).encode()).decode().rstrip("=")

@router.post("/projects/{project_id}/targets", status_code=201)
def create_target(project_id: UUID, body: TargetInput, request: Request, user: User = Depends(get_current_user)):
    target, version = _service(request).create_target(user, str(project_id), body.name, body.origin, body.path_prefixes)
    return {"target_id": str(target.id), "version": _target(version)}
@router.get("/projects/{project_id}/targets")
def list_targets(project_id: UUID, request: Request, cursor: Optional[str] = None, limit: int = Query(20, ge=1, le=100), user: User = Depends(get_current_user)):
    rows, next_cursor = _service(request).list_targets(user, str(project_id), _cursor(cursor), limit)
    return {"items": [{"id": str(target.id), "name": target.name, "status": target.status, "created_at": target.created_at, "latest_version": None if version is None else _target(version)} for target, version in rows], "next_cursor": _encode(next_cursor)}
@router.post("/projects/{project_id}/target-versions/{version_id}/approve")
def approve_target(project_id: UUID, version_id: UUID, request: Request, user: User = Depends(get_current_user)): return _target(_service(request).approve_target(user, str(project_id), str(version_id)))
@router.post("/projects/{project_id}/target-versions/{version_id}/revoke")
def revoke_target(project_id: UUID, version_id: UUID, request: Request, user: User = Depends(get_current_user)): return _target(_service(request).revoke_target(user, str(project_id), str(version_id)))
@router.post("/projects/{project_id}/test-definitions", status_code=201)
def create_definition(project_id: UUID, body: DefinitionInput, request: Request, user: User = Depends(get_current_user)):
    definition, version = _service(request).create_definition(user, str(project_id), body.name, body.objective, body.action_policy, body.assertion_contract)
    return {"definition_id": str(definition.id), "version": _definition(version)}
@router.get("/projects/{project_id}/test-definitions")
def list_definitions(project_id: UUID, request: Request, cursor: Optional[str] = None, limit: int = Query(20, ge=1, le=100), user: User = Depends(get_current_user)):
    rows, next_cursor = _service(request).list_definitions(user, str(project_id), _cursor(cursor), limit)
    return {"items": [_definition_summary(item, None) for item in rows], "next_cursor": _encode(next_cursor)}
@router.get("/projects/{project_id}/test-definitions/{definition_id}")
def get_definition(project_id: UUID, definition_id: UUID, request: Request, user: User = Depends(get_current_user)):
    definition, latest = _service(request).definition(user, str(project_id), str(definition_id))
    return _definition_summary(definition, latest)
@router.get("/projects/{project_id}/test-definitions/{definition_id}/versions")
def list_definition_versions(project_id: UUID, definition_id: UUID, request: Request, cursor: Optional[str] = None, limit: int = Query(20, ge=1, le=100), user: User = Depends(get_current_user)):
    rows, next_cursor = _service(request).definition_versions(user, str(project_id), str(definition_id), _version_cursor(cursor), limit)
    return {"items": [_definition(item) for item in rows], "next_cursor": _encode_version(next_cursor)}
@router.post("/projects/{project_id}/test-definitions/{definition_id}/versions", status_code=201)
def add_definition_version(project_id: UUID, definition_id: UUID, body: VersionInput, request: Request, user: User = Depends(get_current_user)): return _definition(_service(request).add_definition_version(user, str(project_id), str(definition_id), body.objective, body.action_policy, body.assertion_contract))
