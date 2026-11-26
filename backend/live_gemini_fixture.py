"""Explicit operator-only, non-durable Gemini fixture execution."""
from __future__ import annotations

import os
import time
from typing import Callable, Mapping, Optional

from backend.agent_contracts import FixtureAgentRequest
from backend.docker_sandbox import DockerSandbox
from backend.gemini_provider import GeminiPlanningProvider, GeminiPlanningSettings
from backend.planning import PlanningBroker, PlanningProviderError


LIVE_FIXTURE_OPT_IN = "AEGISQA_ENABLE_LIVE_GEMINI_FIXTURE"


def safe_live_fixture_diagnostics(payload: Mapping[str, object]) -> dict:
    """Return only bounded fixture execution facts suitable for smoke output."""
    actions = payload.get("actions")
    action_types = sorted({item.get("kind") for item in actions if isinstance(item, dict) and item.get("kind") in {"navigate", "click", "finish"}}) if isinstance(actions, list) else []
    provenance = payload.get("planning_provenance")
    return {
        "authorized_action_types": action_types,
        "authorized_element_identifiers": ["#increment"] if "click" in action_types else [],
        "planning_steps": len(provenance) if isinstance(provenance, list) else 0,
        "completion": payload.get("completion") if isinstance(payload.get("completion"), str) else "unknown",
        "independent_assertion_verified": payload.get("assertion_verified") is True,
        "safe_failure_reason": payload.get("safe_failure_reason") if isinstance(payload.get("safe_failure_reason"), str) else None,
        "provider_failure_category": payload.get("planning_failure_category") if isinstance(payload.get("planning_failure_category"), str) else None,
        "provider_failure": payload.get("planning_failure_metadata") if isinstance(payload.get("planning_failure_metadata"), dict) else None,
    }


def require_live_fixture_opt_in(environ: Optional[Mapping[str, str]] = None) -> None:
    values = os.environ if environ is None else environ
    if values.get(LIVE_FIXTURE_OPT_IN, "false").strip().lower() != "true":
        raise PlanningProviderError("configuration_failed")


def run_live_gemini_fixture(
    sandbox: DockerSandbox, fixture_image_id: str, request: FixtureAgentRequest,
    environ: Optional[Mapping[str, str]] = None,
    lease_valid: Optional[Callable[[], bool]] = None,
    cancellation_requested: Optional[Callable[[], bool]] = None,
):
    """Run one explicitly authorized fixture packet; never use a durable job."""
    require_live_fixture_opt_in(environ)
    settings = GeminiPlanningSettings.from_environment(environ)
    if settings.timeout_seconds * 1000 > request.deadline_ms:
        raise PlanningProviderError("configuration_failed")
    started = time.monotonic()

    def interrupted() -> bool:
        if lease_valid is not None and not lease_valid():
            return True
        if cancellation_requested is not None and cancellation_requested():
            return True
        return (time.monotonic() - started) * 1000 >= request.deadline_ms

    provider = GeminiPlanningProvider.from_environment(environ, interrupt_check=interrupted)
    return sandbox.run_brokered_agent_fixture(
        fixture_image_id, request, 3, PlanningBroker(provider),
        lease_valid=lease_valid, cancellation_requested=cancellation_requested,
    )
