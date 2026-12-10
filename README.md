# AegisQA — controlled browser-execution foundation

AegisQA contains Phase 0 feasibility experiments and an in-progress Phase 1 control plane for an evidence-driven browser-testing platform. It is not production-ready and does not enable public or arbitrary-target browser execution.

## Implemented Phase 0 capabilities

- A deterministic local Chromium experiment that opens a fixture, clicks a button, verifies the expected result, captures a screenshot, records a Playwright trace, measures duration, and closes cleanly.
- A bounded stateful browser-agent loop: observe → propose → validate → execute → observe. It uses typed `navigate`, `click`, `fill`, `inspect`, and `finish` actions, static policy plus runtime-feasibility checks, deterministic assertions, and an action budget.
- Mock planning by default, with an optional bounded Gemini structured-output planner. Model output remains subject to the same action validation and cannot declare success.
- Sanitized, immutable evidence contracts with canonical JSON, SHA-256 modification detection, run-scoped provenance, and bounded observations. The digest does not authenticate capture or prove correctness.
- Deterministic evidence-based failure classification with conservative `INSUFFICIENT_EVIDENCE` behavior when evidence is missing, invalid, contradictory, or untrusted.
- Controlled F01–F06 browser evaluation for missing/disabled targets, incorrect results, local HTTP 503, declared delay profiles, and ambiguous evidence. The verified Windows/Chromium result is documented as a controlled local experiment, not a real-world reliability claim.

## Current Phase 1 implementation boundary

`backend/` now implements FastAPI health endpoints, OIDC bearer verification, project RBAC, approved target and immutable test-definition versions, PostgreSQL/Alembic persistence, execution submission/history/cancel/manual-retry APIs, a lease-fenced PostgreSQL worker, attempt-scoped sanitized evidence, and deterministic classification recovery. It also supports Docker-contained Chromium and bounded fake-provider fixture modes. A separate default-disabled durable Gemini fixture mode exists, but remains controlled-fixture-only.

The `frontend/` directory contains a read-only dashboard and OIDC session integration. Not implemented: an artifact store/retention worker, audit-log or rate-limit system, production secret management, secure remote HTTPS target egress, cloud deployment, credentialed testing, or public browser automation. Gemini is optional and never an authority for assertions or terminal status.

Read the design records before treating these experiments as a product architecture:

- [MVP definition](docs/product/mvp-definition.md)
- [Security threat model](docs/architecture/security-threat-model.md)
- [Backend and durable execution design](docs/architecture/backend-execution-design.md)
- [Deployment feasibility](docs/architecture/deployment-feasibility.md)

## Requirements

- Windows, macOS, or Linux
- Python 3.8 or later for the original local/mock experiments
- Internet access once to download Playwright's Chromium binary
- Python 3.10 or later for the current Phase 1 backend with `google-genai`

## Setup and P0.1 browser experiment (PowerShell)

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m playwright install chromium
python experiment.py
```

Generated artifacts are ignored under `artifacts\`:

- `fixture-result.png`
- `trace.zip` — inspect with `python -m playwright show-trace artifacts\trace.zip`

## Run the P1.2 backend foundation (PowerShell)

After the shared setup above:

```powershell
python -m uvicorn backend.app:create_app --factory --host 127.0.0.1 --port 8000
```

In a second PowerShell window:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health/live
Invoke-RestMethod http://127.0.0.1:8000/health/ready
```

The process emits structured JSON logs and accepts validated P1.2 configuration variables. Core settings are `AEGISQA_ENVIRONMENT` (`development`, `test`, or `production`), `AEGISQA_DEBUG` (`true` or `false`), `AEGISQA_LOG_LEVEL`, `AEGISQA_SERVICE_NAME`, and `AEGISQA_TRUSTED_HOSTS`. `AEGISQA_DEBUG=true` is rejected in production, and wildcard trusted hosts are rejected. Database configuration is documented below; never place database URLs or other secrets in logs, source control, or test output.

## Local PostgreSQL and migrations (P1.2)

P1.2 uses PostgreSQL only; it does not use SQLite as a substitute for schema or migration checks. Create a local database and provide its URL explicitly. Development has no implicit database URL, and production rejects startup without one.

```powershell
$env:AEGISQA_DATABASE_URL = "postgresql+psycopg://aegisqa:replace-with-local-password@127.0.0.1:5432/aegisqa"
python -m alembic upgrade head
python -m uvicorn backend.app:create_app --factory --host 127.0.0.1 --port 8000
```

Database pool defaults are deliberately small and can be set through `AEGISQA_DATABASE_POOL_SIZE`, `AEGISQA_DATABASE_MAX_OVERFLOW`, `AEGISQA_DATABASE_POOL_TIMEOUT_SECONDS`, and `AEGISQA_DATABASE_CONNECT_TIMEOUT_SECONDS`. Database URLs are never logged. `/health/live` remains process-only; `/health/ready` returns `503` if an explicitly configured database is unavailable.

## OIDC authentication foundation (P1.3-A)

`GET /v1/me` requires a verified RS256 bearer token and a configured PostgreSQL database. Configure all OIDC values together; production requires HTTPS endpoints. Do not log or commit tokens, JWKS responses, or credentials.

```powershell
$env:AEGISQA_OIDC_ISSUER = "https://issuer.example"
$env:AEGISQA_OIDC_AUDIENCE = "aegisqa-api"
$env:AEGISQA_OIDC_JWKS_URL = "https://issuer.example/.well-known/jwks.json"
$env:AEGISQA_OIDC_JWKS_TIMEOUT_SECONDS = "3"
$env:AEGISQA_OIDC_JWKS_CACHE_SECONDS = "300"
```

Health endpoints remain unauthenticated. P1.3-A initially provided identity verification only; later stages added project, execution and frontend session workflows. The application does not provide password or refresh-token APIs.

## Frontend authentication (Stage 3.2)

Local verification reported successful Keycloak login, FastAPI `/v1/me` and `/v1/projects`, PostgreSQL user provisioning, signed-out and authenticated screens, application logout, and repeat login. See [frontend setup](frontend/README.md) and [local Keycloak setup](dev/auth/README.md). This is local functional verification, not production readiness.

The earlier intermittent `token_invalid` cause remains unconfirmed. A previously rendered workspace layout may remain visible until refresh after session expiry; API access remains server-authorized. Application logout deletes the local session but does not terminate Keycloak SSO. Remote-target execution remains disabled.

## Project creation (Stage 3.3.1)

Browser verification on 2026-12-10 confirmed that an authenticated user can create a project, is redirected to its detail page, and sees the active project in the project list. A duplicate slug is rejected with a clear conflict message. PostgreSQL verification confirmed that the creator has an active `administrator` membership. The creation service writes the project and membership in the same transaction.

## Project APIs (P1.3-B)

Authenticated callers can create and list projects at `/v1/projects`. Membership management is project-administrator-only. Project, membership, target, and role information is always resolved server-side from the verified OIDC user; clients cannot authorize themselves with request user IDs or roles.

## Project name editing (Stage 3.3.2-A)

Administrators can update a project's name through `PATCH /v1/projects/{project_id}`. The authenticated browser flow was verified for an administrator. A focused disposable PostgreSQL test passed for administrator access, operator/reviewer denial, nonmember isolation, validation, and preservation of project identity, membership and execution history. Focused frontend tests, TypeScript, lint and production build also passed. Non-administrator browser behavior and expired-session handling have not yet been verified live.

Project archiving (Stage 3.3.2-B) remains blocked pending worker concurrency verification and a safe lock-order and lease-clock refactor. The potential deadlock and stale-clock risks have not yet been reproduced by a PostgreSQL concurrency test; no archive endpoint or lifecycle enforcement has been implemented.

## Read-only members viewer (Stage 3.3.3-A)

Project administrators can view membership UUIDs, roles, and active or revoked status. The administrator browser flow was verified, including the current user's role, status, UUID, and navigation. PostgreSQL membership checks (4 tests), frontend tests (3), TypeScript, and production build passed; lint passed with two existing warnings. Non-administrator direct-page access, revoked-entry rendering, and expired-session behavior have not yet been verified live. Memberships are UUID-only and unpaginated.

## Durable execution persistence (P1.4-A)

P1.4-A adds PostgreSQL tables and migrations for jobs, one attempt per job, and append-only safe execution events. It does not add execution APIs, workers, browser execution, or automatic retries. Job transitions are `queued → claimed → running → terminal|recovery_required`; attempt transitions are `queued → claimed → starting → running → terminal`. Future worker writes must fence on attempt ID, lease token, active state, and an unexpired database-time lease.

P1.4-B adds authenticated project-scoped submission, status/history, cancellation, and manual-retry APIs. Submit with a non-empty `Idempotency-Key` header and a bounded `1.0.0` orchestration request (`deadline_seconds` is 1–3600). The endpoints are:

- `POST /v1/projects/{project_id}/executions`
- `GET /v1/projects/{project_id}/executions`
- `GET /v1/projects/{project_id}/executions/{job_id}`
- `GET /v1/projects/{project_id}/executions/{job_id}/attempts/{attempt_id}`
- `GET /v1/projects/{project_id}/executions/{job_id}/attempts/{attempt_id}/evidence`
- `GET /v1/projects/{project_id}/executions/{job_id}/attempts/{attempt_id}/classification`
- `POST /v1/projects/{project_id}/executions/{job_id}/cancel`
- `POST /v1/projects/{project_id}/executions/{job_id}/retry`

Administrators and operators may submit, cancel, and retry; reviewers may read project-scoped history. Submission and retry atomically write a queued job, its one queued attempt, and safe lifecycle events. A repeated key with the same request returns the original job; a conflicting request returns `409`. Cancellation is idempotent. This milestone still does not execute jobs: a separate worker milestone is required.

Execution history accepts bounded `status` and `retry_of_job_id` filters and uses a stable opaque cursor. Attempt detail excludes lease/worker secrets. Evidence is attempt-scoped, cursor-paginated, and contains only persisted sanitized facts; classification retrieval is advisory and attempt-scoped. Nonmembers and cross-project resources receive safe `404` responses.

## Definition history and findings (Stage 2.2)

Dashboard clients can discover targets with `GET /v1/projects/{project_id}/targets`. Each item includes its latest version and approval state; active project membership is required. Lists use opaque cursors and bounded limits. Follow `next_cursor` until it is null. Execution detail includes the job's single attempt and retry lineage; attempt evidence and classifications are available through the existing attempt routes. These APIs do not enable execution against public targets: worker execution remains restricted to controlled fixtures.

Active project members may list/read immutable test definitions and their version history at `/v1/projects/{project_id}/test-definitions`. Project findings are available at `GET /v1/projects/{project_id}/findings`, with bounded cursor pagination and optional `classification`, `execution_status`, `created_from`, and `created_to` filters. Each finding links only to its project-scoped execution, attempt, and persisted evidence references; it exposes no request snapshot, lease, raw provider packet, or artifact.

## Durable worker (P1.4-C)

The separate PostgreSQL worker claims queued attempts with `FOR UPDATE SKIP LOCKED`, assigns a random lease token, fences heartbeat/state writes on that unexpired token, and sweeps queued deadline expiry or abandoned leases. Run it independently of the API:

```powershell
$env:AEGISQA_WORKER_ID = "local-worker"
$env:AEGISQA_WORKER_POLL_SECONDS = "2"
$env:AEGISQA_WORKER_LEASE_SECONDS = "30"
$env:AEGISQA_WORKER_HEARTBEAT_SECONDS = "10"
python -m backend.worker
```

P1.4-C has no browser executor. A claimed job is safely finalized as `failed` with the internal `executor_unavailable` outcome; it is never marked successful merely by being claimed. Lease tokens are never returned by the API or written to structured logs.

If queued work remains queued, verify the worker has the same explicit PostgreSQL URL as the API and that its deadline has not passed. A worker that loses its lease cannot write again; the sweeper records `lost` / `recovery_required`, and an operator must use the manual retry API. No automatic retry or browser process exists at this stage.

## Approved browser contracts (P1.5-A)

Administrators create pending HTTPS-only target versions at `POST /v1/projects/{project_id}/targets` and explicitly approve/revoke them. Operators create immutable bounded test-definition versions at `/v1/projects/{project_id}/test-definitions`. New public execution submissions must name both `browser_target_version_id` and `test_definition_version_id`; the target must be approved and every allowed navigation must remain inside its approved origin/path prefixes. Revoking a queued bound target deterministically prevents dispatch and the worker finalizes it as `failed`/`target_not_approved`. This is authorization metadata only: browser execution and network isolation remain disabled.

## Child supervisor (P1.5-B)

`backend.supervisor` launches only the fixed `python -m backend.execution_child` entry point with a minimal allowlisted environment and JSON-lines IPC. It enforces startup/runtime/termination deadlines and process-tree termination. The current child is a deterministic no-browser fixture and returns only `executor_unavailable`; it cannot access PostgreSQL or make browser success authoritative.

## Browser containment foundation (P1.5-C1)

Windows supervised children now receive Job Object process-count, job-memory, and hard CPU-rate limits. This is resource containment only. The explicit browser-containment gate remains **closed** on Windows because no enforceable default-deny network or filesystem sandbox exists here; it is also closed on Linux until a rootless container, cgroup, capability, filesystem, and restricted-network deployment is implemented and verified. No browser path may bypass this gate.

For destructive, PostgreSQL-only integration verification, provision a new, empty disposable database separate from development. The suite is opt-in, verifies the live server/database identity for both targets, rejects loopback aliases and default-port variants that identify the same target, and refuses any test database containing user tables or non-system schemas. A name suffix is not evidence of ownership.

## Restricted Docker sandbox (P1.5-C2)

`backend.docker_sandbox` is a separate, fail-closed adapter for a future browser child. It accepts only a locally resolved immutable `sha256:<image-id>` reference, launches only the fixed diagnostic entry point, and uses Docker Linux containers with `--network none`, non-root identity, `no-new-privileges`, all capabilities dropped, a read-only root filesystem, bounded `/tmp`, PID/memory/CPU limits, and Docker's builtin seccomp profile. It never mounts the Docker socket, host directories, or existing containers and never forwards database URLs or lease tokens. It force-removes only generated `aegisqa-sandbox-<id>` containers.

Build and run the explicit local acceptance probe (this creates only the dedicated sandbox image/container):

```powershell
docker build --pull=false --file sandbox\Dockerfile --tag aegisqa-execution-sandbox:local .
$env:AEGISQA_SANDBOX_IMAGE_ID = docker image inspect --format '{{.Id}}' aegisqa-execution-sandbox:local
$env:AEGISQA_RUN_DOCKER_CONTAINMENT_TESTS = "true"
python -m unittest tests.test_docker_sandbox -v
```

The probe checks Docker-reported restrictions plus blocked DNS, external TCP/UDP, host loopback, private-address, and metadata-address connectivity. This is not an approval for Chromium: the local Docker daemon is not verified rootless, no fixture-only egress path exists, and real browser execution remains disabled.

### Controlled fixture network (P1.5-C3)

The development-only fixture probe creates two uniquely named, labeled `--internal` bridge networks. The sandbox and one fixed HTTP fixture join the approved network; an identical unapproved fixture is isolated on the second network. Docker inspection rejects any unexpected approved-network member. The child can use only the fixed alias/path and rejects the fixture's deliberate external redirect before following it. Neither fixture identity, network name, alias, nor endpoint comes from an execution request. This separate HTTP-only development authorization does not weaken the production HTTPS target-approval contract.

```powershell
docker build --pull=false --file sandbox\Dockerfile --tag aegisqa-execution-sandbox:local .
docker build --pull=false --file sandbox\Fixture.Dockerfile --tag aegisqa-controlled-fixture:local sandbox
$env:AEGISQA_SANDBOX_IMAGE_ID = docker image inspect --format '{{.Id}}' aegisqa-execution-sandbox:local
$env:AEGISQA_FIXTURE_IMAGE_ID = docker image inspect --format '{{.Id}}' aegisqa-controlled-fixture:local
$env:AEGISQA_RUN_DOCKER_CONTAINMENT_TESTS = "true"
python -m unittest tests.test_docker_sandbox -v
```

Cleanup removes only containers/networks whose generated names and `com.aegisqa.owner=fixture-boundary` label both match. Docker daemon administrators remain trusted; container networking alone is not a complete defense against a compromised browser and does not itself enable browser execution.

### Controlled Playwright fixture execution (P1.5-C4)

The sandbox image installs Playwright 1.48.0 and its matching Chromium build from the pinned Bookworm base. Its fixed child reuses the Phase 0 `AgentRunner`, `MockPlanner`, `ActionPolicy`, `PlaywrightBrowserTool`, and deterministic assertion path. It accepts only version `1.0` with one of three trusted scenario IDs; it cannot receive URLs, selectors, scripts, credentials, lease tokens, or user commands.

The browser uses the same owned internal fixture network. Docker enforces non-root/no-new-privileges, dropped capabilities, read-only root, seccomp, no host mounts, no published ports, 1 GiB memory, one CPU, 256 PIDs, and 128 MiB bounded `/tmp`/shared memory. Chromium requires that bounded process profile; no Docker control was removed. A child result is accepted only if its bounded versioned schema passes validation; process exit alone is never success.

```powershell
docker build --pull=false --file sandbox\Dockerfile --tag aegisqa-execution-sandbox:playwright .
docker build --pull=false --file sandbox\Fixture.Dockerfile --tag aegisqa-controlled-fixture:local sandbox
$env:AEGISQA_SANDBOX_IMAGE_ID = docker image inspect --format '{{.Id}}' aegisqa-execution-sandbox:playwright
$env:AEGISQA_FIXTURE_IMAGE_ID = docker image inspect --format '{{.Id}}' aegisqa-controlled-fixture:local
$env:AEGISQA_RUN_DOCKER_CONTAINMENT_TESTS = "true"
python -m unittest tests.test_docker_sandbox -v
```

This is limited to controlled local fixtures. P1.5-D1 later connects this exact path to durable jobs; it still does not permit approved public targets or general browser execution.

## Durable fixture-worker dispatch (P1.5-D1)

The worker can opt in to the same fixture-only Docker runtime. A claimed job must retain approved P1.5-A target/test-version bindings and have exactly this bounded orchestration object: `{"mode":"controlled_fixture","scenario_id":"fixture_increment_v1"}` (or the two fixed failure/timeout scenarios). The target is never used as a browser destination. Legacy, malformed, or arbitrary orchestrations finalize as failed without launching Chromium.

```powershell
$env:AEGISQA_FIXTURE_EXECUTION_ENABLED = "true"
$env:AEGISQA_FIXTURE_SANDBOX_IMAGE_ID = docker image inspect --format '{{.Id}}' aegisqa-execution-sandbox:playwright
$env:AEGISQA_FIXTURE_IMAGE_ID = docker image inspect --format '{{.Id}}' aegisqa-controlled-fixture:local
python -m backend.worker
```

This opt-in is rejected in production. The worker retains the lease, heartbeats while monitoring Docker, and maps only a validated `assertion_passed` result to `succeeded`; cancellation/deadline interruption wins over late output. It does not send database URLs, lease tokens, or API credentials to Docker.

## Durable fixture evidence (P1.5-D2)

Migration `20261122_01` adds append-only, attempt-linked sanitized evidence. The parent—not the Docker child—creates finalized Phase 0 `EvidenceRecord` values and SHA-256 digests after validating the bounded result envelope. Success and failed assertions persist observation, action, and assertion records atomically with the fenced terminal transition. Execution detail returns only bounded sanitized evidence summaries to active project members.

```powershell
$env:AEGISQA_DATABASE_URL = "postgresql+psycopg://aegisqa:replace-with-local-password@127.0.0.1:5432/aegisqa"
$env:AEGISQA_TEST_DATABASE_URL = "postgresql+psycopg://aegisqa:replace-with-test-password@127.0.0.1:5432/aegisqa_test"
$env:AEGISQA_RUN_POSTGRES_INTEGRATION_TESTS = "true"
python -m unittest tests.test_database -v
```

The test harness creates one random `aegisqa_it_<uuid>` schema per integration-test class, uses that same schema for Alembic and ORM connections, and drops only that schema during cleanup—even after a failed assertion or migration. It never deletes tables from `public`. Normal explicit migrations continue to use `AEGISQA_DATABASE_URL` and do not require the opt-in flag.

## Deterministic durable failure classification (P1.5-D3)

Migration `20261123_01` adds one immutable, attempt-scoped deterministic classification result. Only committed failed-attempt evidence is reconstructed as digest-verified Phase 0 records. The Phase 0 classifier remains authoritative; missing, malformed, tampered, cross-attempt, or untrusted evidence fails closed to insufficient evidence. Classification is advisory: it never changes execution status, and a failed assertion without an independently trusted assertion contract does not prove an application defect.

The worker's bounded maintenance sweep also recovers failed attempts that have committed evidence but no classification, such as a crash between finalization and the advisory write. Recovery never reruns Chromium or changes the terminal job/attempt/evidence state; the attempt-level unique constraint resolves concurrent recovery safely.

## Bounded agent experiment

Mock planning is the default and uses only the deterministic local fixture:

```powershell
python agent_experiment.py
```

It writes an ignored structured log to `artifacts\agent-execution.json`.

### Optional Gemini planner (P0.3B experiment)

This command makes a real provider call. It is explicit, bounded, and requires Python 3.9+ plus a configured API key. Never place the key in source control or generated evidence.

```powershell
$env:GEMINI_API_KEY = "your-key"
$env:AEGISQA_MODEL = "gemini-2.5-flash-lite"
python agent_experiment.py --planner gemini
```

See [the P0.3B record](docs/phase-0-p0.3b-gemini-planner.md) for provider bounds, costs, and limitations.

### Opt-in live Gemini fixture smoke test (P1.6-D2)

This is a separate, non-durable operator smoke test. It is disabled by default, does not use PostgreSQL worker jobs, and can only reach the fixed local Docker fixture. The key remains in the trusted parent process; it is not placed in Docker, IPC, logs, or evidence. Run it only after building the existing pinned sandbox and fixture images:

```powershell
$env:AEGISQA_ENABLE_LIVE_GEMINI_FIXTURE = "true"
$env:AEGISQA_RUN_LIVE_GEMINI_FIXTURE_TESTS = "true"
$env:GEMINI_API_KEY = "your-key"
$env:AEGISQA_GEMINI_MODEL = "gemini-2.5-flash-lite"
# Default: structured_json. Set only to use the explicit text-JSON compatibility mode.
$env:AEGISQA_GEMINI_RESPONSE_MODE = "validated_text_json"
$env:AEGISQA_SANDBOX_IMAGE_ID = docker image inspect --format '{{.Id}}' aegisqa-execution-sandbox:playwright
$env:AEGISQA_FIXTURE_IMAGE_ID = docker image inspect --format '{{.Id}}' aegisqa-controlled-fixture:local
python -m unittest tests.test_live_gemini_fixture.LiveGeminiFixtureSmokeTest -v
```

The default `structured_json` mode uses Gemini JSON MIME/schema configuration. `validated_text_json` is an explicit compatibility mode for providers that reject JSON MIME: it requests only one JSON action object and locally rejects prose, Markdown fences, duplicate keys, multiple objects, malformed or oversized output before the unchanged planning-contract validation. It is not a fallback and does not retry. The adapter permits at most three planning calls, 128 output tokens per call, 4,096 cumulative input tokens, 384 cumulative output tokens, and a 10-second per-call timeout (all bounded further by the 30-second fixture request deadline). A provider error or an independently failed assertion is not success.

### Durable Gemini fixture mode (P1.6-D3)

The worker has a separate default-disabled `controlled_fixture_durable_gemini` mode. It is server-bound from immutable target/definition state; clients, Docker children, and IPC packets cannot select a provider or supply credentials. It requires parent-only `GEMINI_API_KEY`, `validated_text_json`, fixture execution, and timeout/lease/deadline validation. Parent-built evidence stores only bounded provider provenance and safe failure metadata. This remains fixture-only; it is not a production Gemini deployment or public-target capability.

If an explicitly approved operator must compare exactly one request shape without Docker or browser execution, run one selected parent-only variant. It prints only variant/success/status/code/structured-output validity and never prints the key, prompt, request, response, headers, or exception message:

```powershell
$env:AEGISQA_ENABLE_GEMINI_HTTP400_DIAGNOSTIC = "true"
python -m backend.gemini_diagnostic --variant A # minimal text baseline
python -m backend.gemini_diagnostic --variant B # JSON MIME only
python -m backend.gemini_diagnostic --variant C # JSON MIME + minimal schema
python -m backend.gemini_diagnostic --variant D # JSON MIME + action schema
python -m backend.gemini_diagnostic --variant E # full AegisQA configuration
python -m backend.gemini_diagnostic --variant F # exact validated-text request
```

Run one command per invocation; each permits one API request and no retry.

## Controlled F01–F06 evaluation

After Playwright setup, run the local controlled browser evaluation:

```powershell
python -m failure_intelligence.browser_evaluation
```

It writes sanitized, ignored outputs below `artifacts\p0.4c\`. The P0.4C documentation records both the verified Windows run and the limitations of the controlled fixture scenarios.

## Tests

```powershell
python -m unittest discover -s tests -v
```

Some browser-dependent tests skip when Playwright/Chromium is unavailable; a skipped test is not a passing browser validation. See the phase records for results actually executed in each environment.
