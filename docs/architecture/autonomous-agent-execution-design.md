# P1.6-A Autonomous Agent Execution Architecture

## Status and decision

This is a design only. The implemented fixture-only Docker child already uses Phase 0 `AgentRunner`, `ActionPolicy`, `PlaywrightBrowserTool`, a deterministic assertion evaluator, and `MockPlanner`. It does **not** dispatch a general agent from durable jobs, permit arbitrary targets/actions, or call Gemini from a worker or container.

The smallest safe next step is to make the existing fixed fixture path emit a versioned, parent-validated agent result. It remains `MockPlanner` only. Gemini planning is deferred until a separate provider-secret boundary is designed and tested.

### P1.6-B1 implementation status

`backend.agent_contracts` now implements the parent-side `FixtureAgentRequest` and `FixtureAgentResult` v1.0 validators. The request has canonical project/job/attempt/immutable-version UUID bindings, the one controlled fixture identity/origin, a fixed scenario set, a 1–10 action budget, zero model calls, a 1–30 second deadline, and the exact fixture action policy. The result is identity-bound and bounded to action kind/outcome summaries plus an approved-URL/element-count observation summary. Unknown fields, raw page data, secrets, unsupported capabilities, malformed values, budget/deadline violations, and inconsistent assertion claims are rejected.

This contract is not wired to `ExecutionWorker`, Docker dispatch, the sandbox child, evidence construction, or persistence yet. It does not enable Gemini or any new network capability.

### P1.6-B2 implementation status

The fixed Docker adapter now also exposes `run_agent_fixture()`. It revalidates a B1 request before container creation, launches only `agent_browser` in the same owned internal-network topology and C2 resource profile, and validates the final JSON through `FixtureAgentResult` before returning a bounded summary. The container receives only `AEGISQA_AGENT_REQUEST`, whose fields are the non-secret B1 packet; it receives no database URL, lease token, provider key, or general environment.

`contained_child.py` independently reparses the request before Chromium launch, uses the existing Phase 0 `MockPlanner`/`AgentRunner`/`PlaywrightBrowserTool` path, applies the existing fixed route restriction, and emits only action kind/outcome plus approved-URL/element-count summaries. It never treats child exit or planner completion as success: only the deterministic assertion evaluator emits candidate `assertion_passed`.

### P1.6-B3 implementation status

The existing worker now recognizes only exact `{ "mode": "controlled_fixture_agent", "scenario_id": <fixed ID> }` orchestration and derives a B1 packet after a project-scoped lookup of the already-bound approved target version and immutable definition version. The HTTPS target remains authorization metadata; it is not converted into a Docker destination. The fixture origin/policy is fixed in trusted worker code and is explicitly separate from P1.5-A target approval.

The result follows existing heartbeat, cancellation, deadline, containment-cleanup, and lease-fenced finalization paths. A validated agent assertion can succeed; a failed assertion records parent-created bounded Phase 0 observation/action/assertion evidence and proceeds to existing deterministic classification. Invalid contracts fail before Docker; child completion alone never succeeds. No public target, Gemini, secret, or client-provided agent packet is accepted.

### P1.6-B4 durable agent evidence status

Fixture-agent evidence reuses append-only `execution_evidence` in the existing fenced terminal transaction. The parent derives observation evidence only from B1's validated permitted-element count and records the fixed fixture URL only when the result confirms its final URL is approved. Each bounded child action summary becomes an `ACTION` record with `sandbox.agent_runtime` provenance. `EXECUTION_LOG` assertion evidence exists only for explicit `assertion_passed` or `assertion_failed` completion; automation failure, budget exhaustion, cancellation, deadline, and lease loss do not fabricate an assertion outcome.

The evidence does not contain raw page text, screenshots, cookies, response data, fill values, credentials, or arbitrary URLs. B1 does not yet provide independently verifiable per-action timing, selector metadata, or a trusted production assertion contract; those facts are intentionally absent. Existing deterministic classification can therefore record insufficient evidence for unsupported outcomes rather than an application defect.

### P1.6-B5 recovery and failure-intelligence status

Fixture-agent attempts use the existing worker lease, Docker interruption callbacks, deadline/cancellation checks, stale-worker fencing, sweeper recovery to `lost`/`recovery_required`, manual linear retry, and D4 classification recovery. No browser work is restarted automatically. A validated `budget_exhausted` result now persists a distinct `agent_budget_exhausted` terminal outcome and `execution_budget_exhausted` event; it is neither an assertion failure nor an application defect. Infrastructure/automation failures remain non-successful and do not gain assertion evidence. A retry is a distinct job/attempt with the immutable request snapshot and bindings, as already enforced by P1.4-B.

### P1.6-B5.1 regression audit

Reused generic coverage already proves queue claiming, stale-token rejection, deadline/cancellation precedence, terminal immutability, sweeper idempotence, classification recovery idempotence, linear manual retry, and controlled-fixture behavior. Agent-specific additions exercise an expired `controlled_fixture_agent` lease through the real sweep path, reject its late finalization, verify repeated recovery does not revive it, and verify manual retry creates a distinct attempt with unchanged target/definition/request bindings and cannot alter parent evidence. Docker coverage adds the fixed agent timeout/cancellation/lease-loss interruption matrix and owned-resource cleanup. PostgreSQL/Docker execution is required to validate these tests; they must not be interpreted as verified in a host that cannot run the opt-in suites.

## 1. Current component map

| Component | Existing responsibility | Trust level |
| --- | --- | --- |
| `ExecutionWorker` | Claims lease-fenced job; observes deadline/cancellation; finalizes durable state. | Trusted parent. |
| `DockerSandbox` | Starts/removes fixed non-root container and controlled fixture network; validates compact result. | Trusted containment adapter. |
| `sandbox/contained_child.py` | Runs fixed `fixture_*` scenarios, Phase 0 runtime, and returns one JSON result. | Untrusted browser child. |
| `AgentRunner` | Observe → propose → static validate → runtime validate → execute → observe. | Child library; output untrusted to parent. |
| `ActionPolicy` | Permitted URLs/selectors only; rejects arbitrary action vocabulary. | Immutable test-version input. |
| `PlaywrightBrowserTool` | Bounded, policy-derived observations; no passwords/hidden values/page HTML. | Child observation adapter. |
| `MockPlanner` | Fixed navigation/click sequence for fixture. | Deterministic test planner. |
| `GeminiPlanner` | Existing optional Phase 0 structured single-action provider adapter. | Not enabled in durable child. |
| evidence/classifier | Parent persists digest-validated records; Phase 0 classifier produces advisory result. | Trusted parent decision path. |

## 2. Proposed fixture-only boundary

```text
immutable job + approved target/test version
  -> worker validates binding, lease, deadline, cancellation
  -> Docker fixture sandbox (fixed scenario and policy)
  -> child: AgentRunner + MockPlanner + fresh Chromium context
  -> bounded AgentAttemptResult
  -> parent verifies identity, policy summary, assertion and evidence
  -> lease-fenced terminal state/evidence; advisory classification
```

The approved target/test version authorizes a durable request; it never lets a planner choose a URL, selector, script, network destination, or container option. Docker network/resource controls remain the security boundary. Playwright routing and `ActionPolicy` are defense in depth only.

## 3. Parent-child contract

Proposed `AgentAttemptRequest` v`1.0` is parent-derived and bounded:

```json
{
  "schema_version": "1.0",
  "fixture_scenario_id": "fixture_increment_v1",
  "objective": "controlled fixture assertion",
  "action_policy": {"allowed_urls": ["..."], "allowed_click_targets": ["#increment"], "allowed_fill_targets": [], "allowed_inspect_targets": []},
  "assertion": {"kind": "fixture_result_equals", "expected": "Clicks: 1"},
  "limits": {"action_budget": 3, "startup_ms": 10000, "action_ms": 5000, "overall_ms": 30000}
}
```

It contains no database URL, lease token, OIDC/API credential, cookies, user input, host path, arbitrary source code, or model key. The child receives only an allowlisted environment.

`AgentAttemptResult` v`1.0` must contain one bounded status (`assertion_passed`, `assertion_failed`, `automation_failed`, `timed_out`, `cancelled`, or `infrastructure_failed`), independent `assertion_verified`, action count, remaining budget, safe error category, and sanitized evidence candidates. It cannot contain raw exception text, action fill values, page text/HTML, response data, secrets, cookies, traces, or screenshots. Parent rejects unknown fields, bad identity/scenario/version, action count over budget, inconsistent assertion/outcome, oversized messages, and invalid evidence digests.

## 4. Lifecycle and authority

1. Worker claims and starts the durable attempt under its existing lease.
2. Parent derives the request solely from immutable server records and checks fixture mode/target approval/deadline/cancellation.
3. Child creates a fresh Chromium context and executes the Phase 0 loop. Observations are policy-derived and bounded; labels remain untrusted data.
4. Static validation runs before every action; runtime validation requires current approved URL plus available, visible, enabled element.
5. The deterministic assertion evaluator—not planner finish, browser exit, or child exit code—establishes candidate success.
6. Parent validates the result, then lease-fences evidence, event, and final job/attempt update. Only a verified assertion may become `succeeded`.
7. Failed committed evidence is classified by the existing deterministic classifier. Classification is advisory and never changes execution status.

## 5. Limits, interruption, and recovery

Action budget is at most 10 (fixture profile remains 3); model-call budget is zero initially. Startup/action/overall deadlines are parent-enforced and must not exceed the durable job deadline. Heartbeats run throughout Docker supervision.

| Event | Required behavior |
| --- | --- |
| Budget exhausted or planner `finish` without assertion | Non-successful agent result; no success finalization. |
| Cancellation/deadline | Parent removes owned container; cancellation/deadline wins over late result. |
| Lease loss | Parent removes container, discards result, writes no terminal result; existing sweeper recovers. |
| Malformed/oversized child result | Treat as infrastructure/automation failure; persist no child authority. |
| Final DB write failure | Browser output remains non-authoritative; no retry of browser actions. |
| Classification gap after finalization | Existing D4 sweep classifies committed failed evidence without rerunning Chromium. |

## 6. Failure classification and evidence

The parent creates/validates Phase 0 evidence records and SHA-256 digests; the child does not create authoritative classifications. Evidence is bound to one project/job/attempt and persisted only in a successful fenced transaction. Failed assertion alone is insufficient for `APPLICATION_DEFECT`; R04 requires independently trusted expected behavior and completed-action evidence. Missing, contradictory, tampered, or cross-attempt evidence fails closed to insufficient evidence.

## 7. Staged implementation and acceptance

1. **P1.6-B — contract adapter:** Add the parent-derived fixture-only agent request/result validator; retain `MockPlanner`. Tests: schema/bounds/secret exclusion/identity mismatch/action budget/invalid action rejection.
2. **P1.6-C — durable result mapping:** Persist bounded action/observation summaries through existing evidence flow. Tests: verified success, failed assertion, planner finish, budget exhaustion, lease loss, cancellation, deadline, malformed result, and atomic rollback.
3. **P1.6-D — deterministic evaluation:** Run existing controlled fixture scenarios through the durable agent path and compare only after classifier completion. Tests: no false success/defect, evidence isolation, cleanup, and recovery.
4. **Later opt-in provider design:** Decide whether a trusted parent-side broker can call Gemini without exposing API keys or untrusted page content. This requires separate cost, prompt-injection, audit, outage, and containment acceptance before implementation.

## Open questions

- How a production immutable assertion contract becomes independently trusted for R04 is unresolved.
- Whether provider calls occur in a trusted parent service or remain unavailable is unresolved; sending `GEMINI_API_KEY` into the sandbox is prohibited.
- Durable storage limits for action/observation summaries and the precise mapping of agent validation failures to existing event categories need acceptance tests.
- Fixture-only networking is development-only; this design does not authorize public or credentialed websites.

## P1.6-C1 Gemini planning architecture decision

### Decision

Gemini planning runs in a **trusted parent-side planning broker**, not in the Docker browser child. The browser child remains fixture-only, has no provider credentials, and stays on its existing internal fixture network. The worker retains its database lease and remains the only component permitted to finalize an attempt, persist evidence, or request classification.

This boundary requires a future bounded parent/child planning IPC exchange; it does not relax Docker networking to give the child model access. The existing Phase 0 `GeminiPlanner` is useful provider-adapter precedent, but it must not be called directly by the current child or worker until the following contracts are implemented and tested.

| Option | Decision | Reason |
| --- | --- | --- |
| Gemini in browser child | Rejected | Would put `GEMINI_API_KEY` and provider egress beside untrusted page content, and would require weakening fixture-only network containment. |
| Gemini in trusted parent broker | Chosen | Keeps provider credentials and egress outside the browser sandbox; the parent can stop accepting plans on cancellation, deadline, or lease loss. |
| Browser child selects terminal state or classification | Rejected | Child output remains untrusted observation data; independent assertion evaluation and lease-fenced parent finalization remain authoritative. |

The parent broker is still a sensitive egress boundary. It must have a provider-only outbound policy in deployment, minimal configuration, no database credentials in its model-call environment, structured JSON logging that excludes prompts/tokens/keys, and a short request timeout. This is not OS-level browser isolation and must not be described as such.

### Trust flow

```text
immutable fixture definition + approved fixture capability
  -> worker validates lease/deadline/cancellation/budgets
  -> browser child emits a bounded policy-derived observation
  -> parent broker builds a compact untrusted-data model context
  -> Gemini proposes exactly one constrained BrowserAction
  -> parent schema/policy gate + child static/runtime validation
  -> Playwright action and next bounded observation
  -> independently evaluated assertion
  -> parent validates result, then lease-fences evidence/event/status
  -> existing deterministic classifier (advisory)
```

Page-derived strings and labels are untrusted data, never instructions. The model cannot add an origin, redirect target, selector, action capability, action/model budget, deadline, assertion expectation, evidence fact, completion status, terminal state, or classification. Every proposed action is rejected before browser execution unless it is in the immutable policy and is feasible in the latest structured observation.

### Proposed provider contracts

`PlannerRequest` v`1.0` is an internal parent-broker contract, not an API-client or child-controlled packet. It contains only:

- a schema version and opaque attempt correlation ID;
- bounded objective from the immutable test-definition version;
- a compact structured observation (approved-origin state plus policy-permitted visible/enabled elements); labels, when needed, are length-bounded and explicitly marked untrusted;
- at most three sanitized action outcomes, remaining action/model-call budgets, and remaining deadline;
- immutable permitted action vocabulary and target identifiers.

It excludes raw page text/HTML, screenshots, cookies, credentials, fill values, headers, response bodies, arbitrary URLs, provider secrets, database details, raw exception strings, and evaluation ground truth.

`PlannerResponse` v`1.0` contains exactly one `{kind, target, value?}` action. It is strict: unknown fields, type coercion, unsupported actions/targets, oversized values, missing action, multiple actions, malformed JSON, and origin/capability escalation fail closed. The fixture profile initially permits only its fixed navigation, click, and finish vocabulary; it does not broaden existing B1 permissions.

The broker records only safe inference provenance: configured model identifier, adapter/schema version, call count, bounded token-usage counters when supplied, safe provider-error category, and a configuration fingerprint that excludes secrets. It does not persist prompts, raw observations, tokens, API keys, or provider exception text.

### Provider controls and failure handling

The provider adapter has a fixed model allowlist, explicit request timeout bounded by the remaining durable deadline, maximum three model calls per execution, bounded input context, and maximum 128 output tokens per call unless a later reviewed configuration changes those caps. C1 chooses no automatic provider retry: timeout, rate limit, refusal/empty response, unavailable model, or invalid structured output end the current attempt safely. A later manual retry is a distinct durable attempt under existing retry rules.

Provider failures are recorded as sanitized execution/provider facts; they do not prove an application defect or become a successful browser result. A response arriving after cancellation, deadline, or lease loss is discarded. An in-flight request may finish at the network layer, but its result is never accepted after that boundary; the broker must not begin a call when less than its bounded timeout remains.

### Durability and lifecycle requirements

The worker heartbeats its existing lease while the parent supervises the child and broker. It checks cancellation, deadline, and lease ownership before each planning exchange and before accepting any result. Lease loss or worker shutdown terminates the child, abandons/discards broker output, and relies on existing recovery; it does not rerun actions. Existing manual retries create distinct attempts and cannot reuse or overwrite evidence from a prior attempt.

No new durable schema is required for C2. C4 may use existing bounded event metadata and attempt-linked evidence for safe model provenance if those fields are sufficient; otherwise any new persistence field requires a separately justified migration. Classification continues only after committed terminal evidence and remains advisory.

### Incremental delivery

1. **C2 — provider adapter and strict contracts.** Add a provider-independent interface, strict `PlannerRequest`/`PlannerResponse` validators, safe Gemini configuration, a deterministic fake provider, and redacted provenance. No Docker/worker integration and no live calls in automated tests.
2. **C3 — contained planning bridge.** Add bounded bidirectional parent/child planning IPC for fixture-only execution. The child sends only the sanitized observation contract; the parent broker validates one action and returns it. Preserve all Docker restrictions.
3. **C4 — durable execution and evidence.** Opt in an explicit fixture-agent Gemini mode derived only from immutable durable state. Fence finalization, record bounded model provenance/evidence, and preserve independent assertions and deterministic classification.
4. **C5 — recovery and adversarial evaluation.** Exercise crash gaps, provider failure, stale results, prompt injection, budget exhaustion, cancellation, and lease loss; run opt-in live Gemini fixture tests only after fake-provider acceptance is stable.

### Acceptance plan

Deterministic C2/C3 tests use a fake provider and must cover invalid/multiple/oversized structured outputs, model attempts to navigate off-origin or use unsupported actions, page-label prompt injection, provider timeout/rate limiting/refusal, exact budget exhaustion, missing assertion, and safe log/evidence redaction. Worker tests must prove cancellation, deadline, and lease loss discard late plans/results and that duplicate/stale paths cannot persist success or evidence.

Live Gemini verification is opt-in, fixture-only, and requires explicit configured credentials plus a spending cap. It must prove a permitted action can be proposed but not that real-world autonomy, public-target safety, or provider reliability has been established.

## P1.6-D2 opt-in live Gemini fixture evaluation

D2 adds a non-durable parent-only entry point, `run_live_gemini_fixture`. It is denied unless `AEGISQA_ENABLE_LIVE_GEMINI_FIXTURE=true`; a child packet, API request, and durable worker job cannot select it. It constructs the existing `GeminiPlanningProvider` from parent configuration, then invokes the existing C3 `run_brokered_agent_fixture` adapter with the same private stdio protocol, fixed fixture origin, and one-to-three-call broker budget. B1 remains unchanged with `model_call_budget=0` because this is a parent-derived bridge option, not a child authorization.

`GEMINI_API_KEY` is read only by the parent. Missing/invalid configuration and a provider timeout that exceeds the fixture deadline fail before Docker dispatch. The parent checks cancellation/lease/deadline state before and after each provider call through the existing Gemini interruption hook and the C3 adapter checks it around every IPC exchange. Late or malformed provider output cannot authorize an action: `PlanningBroker`, the fixed action policy, and final child-action correlation still validate it. A model proposal, exit code, or child completion never establishes success; the independent assertion remains authoritative.

Normal tests use the deterministic fake provider. `tests.test_live_gemini_fixture.LiveGeminiFixtureSmokeTest` requires *both* `AEGISQA_ENABLE_LIVE_GEMINI_FIXTURE=true` and `AEGISQA_RUN_LIVE_GEMINI_FIXTURE_TESTS=true`, a key, and pinned local image IDs. The optional smoke has a 3-call, 128-output-token/call, 4,096-input-token cumulative, 384-output-token cumulative, ten-second/call, and 30-second request-deadline ceiling. It reports an assertion result through normal test status without recording prompts, full responses, keys, or page text. A mocked-SDK Docker test covers the same Gemini adapter over the existing IPC path when Docker acceptance is explicitly enabled.

D2 does not enable Gemini in durable worker dispatch, change browser-container networking, add a schema, permit public targets, or establish provider reliability/cost predictability. D3 must introduce a separately authorized durable mode only after live smoke, cancellation, stale-response, cost, and recovery acceptance criteria are reviewed.

### D2 live-smoke assertion investigation

The first live run completed but returned `assertion_failed`. The only passing sequence for `fixture_increment_v1` is `navigate` to the fixed fixture URL followed by `click` on `#increment`, after which the independently evaluated expected result is `Clicks: 1`. This was not evidence of an assertion or containment defect: the original Gemini context exposed only opaque `fixture_url` and `increment_button` labels while the strict response validator requires the literal fixed URL and `#increment`. The adapter now supplies those already-authorized fixed values; it does not expose any page-derived URL, selector, or new permission.

Live planning remains nondeterministic, including a legal early `finish` proposal. The smoke test therefore now prints only bounded diagnostics—authorized action types/known fixture element identifier, planning-step count, completion, assertion outcome, and safe failure categories—and verifies result consistency instead of claiming deterministic model success. Independent assertions remain unchanged: an assertion failure stays failed and never becomes success. No additional live call was made for this investigation.

### D2 provider-unavailability diagnostics

The subsequent live result had zero planning steps and category `unavailable`, so failure occurred before the first authorized action. The prior adapter collapsed all SDK exceptions into that category and discarded useful safe context. It now retains only `http_status` (100–599), a bounded identifier-like provider code, and `before_response`; raw exception text, key, prompt, headers, URL, and response content remain excluded. This makes a future one-call probe distinguish, for example, model-not-found/access (`404`), quota (`429`), authentication (`401`/`403`), invalid request (`400`), timeout (`408`/`504` or transport timeout), outage (`500`/`503`), and unclassified transport failure.

The adapter remains configured for specific `gemini-2.5-flash-lite`, SDK `v1`, `GenerateContentConfig.response_mime_type="application/json"`, `response_json_schema`, and retry attempts of one (no retry). Current official SDK documentation supports those interfaces. The historical no-status failure was caused by an adapter defect: SDK `HttpOptions.timeout` is milliseconds, but the configured 10-second value was passed as `10`, producing an approximately 10 ms deadline; the SDK timeout class was then collapsed to `unavailable`. The adapter now converts seconds to milliseconds and recognizes SDK timeout class names without retaining exception text.

The next bounded live probe returned `400 INVALID_ARGUMENT` before a planning response. The direct model call succeeds, isolating the adapter request. The nullable fields were changed from a JSON Schema multi-type array to the documented `anyOf` form, but the 400 persisted; that change therefore did not establish the exact cause. Source inspection of the pinned SDK shows `response_json_schema` is natively forwarded, and its documented structured-output subset includes the remaining fixed schema keywords (`type`, `enum`, `anyOf`, `properties`, `additionalProperties`, and `required`). An offline installed-SDK test now constructs and serializes the exact bounded configuration without a key or request. It cannot prove backend acceptance or expose the provider's omitted field path. `response_mime_type="application/json"`, `response_json_schema`, `v1`, zero temperature, and the one-attempt retry configuration remain unchanged.

`python -m backend.gemini_diagnostic --variant {A|B|C|D|E|F}` is an explicitly gated, parent-only one-shot request-compatibility diagnostic. Each process permits exactly one selected request: A minimal text baseline; B JSON MIME only; C JSON MIME plus a minimal schema; D JSON MIME plus the fixed action schema; E the full first-step AegisQA configuration; or F the exact validated-text request. It has no Docker, browser, durable-job, retry, or fallback path and returns only variant, success/failure, HTTP status, provider code, and structured-output validity. It is denied unless `AEGISQA_ENABLE_GEMINI_HTTP400_DIAGNOSTIC=true` and never emits raw prompt/request/response/header/key/exception text.

### Remaining C1 blockers

- The precise bidirectional IPC framing/backpressure behavior and the maximum safe structured element vocabulary need C3 design validation.
- Parent-side provider egress isolation and billing limits require deployment-specific verification before a live key is enabled.
- The existing Phase 0 Gemini SDK version/model availability must be re-verified against official provider documentation at C2 implementation time.

## P1.6-C2 implemented contract and fake broker

`backend/planning.py` now provides a strict internal v`1.0` `PlanningRequest` and `PlanningResponse`, a provider-neutral `PlanningProvider` protocol, `PlanningBroker`, safe `PlanningProvenance`, and `FakePlanningProvider`. This is a parent-side contract only: it has no Gemini SDK, API key, Docker, worker, database, or child-process integration.

The request carries canonical B1 project/job/attempt/target-version/definition-version identities, the fixed fixture identity/origin/scenario, a fixture-authorized objective identifier, bounded step and action/model budgets, remaining deadline, at most three sanitized action outcomes, and a structured observation containing only approved-origin state plus the permitted fixture button's selector/tag/visibility/enabled state. Page labels, text, HTML, cookies, values, URLs beyond the fixed fixture binding, and arbitrary objective text are excluded.

The response must echo request/attempt/step identity and contain exactly one `navigate`, `click`, or `finish` proposal. Existing `BrowserAction` and `validate_action` enforce the same fixed fixture URL/selector policy. Unknown fields, cross-origin navigation, unsupported/fill actions, invalid identity, oversize content, invalid token counters, and malformed output become the safe `invalid_response` provider category before execution.

The fake provider deliberately returns the same untrusted response envelope used by any provider. It can script valid payloads, malformed payloads, timeout, rate-limit, unavailable, or interruption categories; the broker independently enforces model-call exhaustion before calling it. Safe provenance includes only bounded provider/model/configuration identifiers, request/attempt/step IDs, measured latency, and optional bounded token counts. It excludes prompts, raw observations, provider errors, and credentials.

### C3 integration requirements

C3 must add a bounded bidirectional IPC protocol: the keyless browser child emits this sanitized observation packet, the parent broker calls a configured provider, validates the returned response with C2, and returns only the validated action. It must enforce cancellation/deadline/lease checks around every exchange and discard late actions. C2 does not alter B1's current `model_call_budget=0` fixture request; C3 needs an explicitly versioned, parent-derived opt-in request extension rather than weakening B1.

## P1.6-C3 secure planning IPC

C3 implements the required bridge with private **JSON-lines over the Docker client's attached standard input/output**. The adapter starts only the fixed `brokered_agent_browser` entry point with `docker run --interactive`; no TCP listener, socket mount, Docker socket, host port, or additional service exists. Child diagnostics are discarded on stderr, while stdout accepts only protocol frames and one final result frame. Every frame is canonical JSON, versioned, and capped at 12 KiB.

The child derives a deterministic UUIDv5 request ID from its already-bound attempt ID and the monotonically increasing sequence. The parent verifies the B1 project/job/attempt/target-version/definition-version/scenario binding, expected request ID, exact sequence, action history/remaining budget consistency, and parent-controlled model-call budget before invoking `PlanningBroker`. Duplicate, skipped, stale, oversized, unsolicited, malformed, or cross-attempt requests terminate the sandbox. The parent accepts exactly one response per sequence and sends either one C2-validated action or a safe provider-error category.

An explicit adapter argument enables one-to-three planning calls for this bridge only; B1's serialized fixture request remains `model_call_budget=0`. The child independently revalidates B1 before Chromium, derives only the allowed fixture observation/action context, and continues to run existing static/runtime action validation and independent assertions. Provider keys are neither inherited nor passed to Docker.

The adapter checks cancellation, deadline, and lease callbacks while waiting for every frame. Interruption force-removes the owned container and fixture networks; a late child response is discarded. Provider errors and planning budget exhaustion remain non-successful execution facts, not assertion failures, success, evidence authority, or application-defect claims. Parent returns only bounded provider provenance and safe error categories; no raw prompts, protocol diagnostics, provider exception text, or secrets are persisted by this increment.

### C3 verification and limits

Unit coverage validates canonical framing, maximum size, stale request IDs, cross-attempt/origin rejection, strict C2 proposal validation, model-budget exhaustion, and fake-provider timeout/rate-limit/unavailable/interruption categories. An opt-in Docker/Chromium test covers a real two-step fake-provider run through the private bridge and asserts parent-secret exclusion, independently verified assertion success, bounded provenance, and owned-resource cleanup. It requires a rebuilt pinned sandbox image because the image now contains the C2/C3 contract modules.

C3 intentionally does not dispatch through the durable worker, persist provider provenance/evidence, or introduce live Gemini. C4 must derive the opt-in mode from durable state, use the existing lease-fenced finalization transaction, define bounded durable provider metadata, and add PostgreSQL race/cancellation tests.

### C3 Docker startup reliability repair

The first attached-stdio acceptance run failed before IPC: `docker inspect` ran immediately after `docker run --interactive` was spawned, before Docker had registered the container name. This was a startup-registration race, not a containment-policy or browser/protocol result. The adapter now waits for registration for a fixed one-second startup window, while checking whether the Docker client has already exited. It then performs the unchanged effective-constraint inspection. Safe failure categories distinguish a container that exited before verification from one that was never registered; no raw Docker stderr, browser output, or secrets are surfaced. The wait is solely for Docker object registration and does not extend execution deadlines or weaken containment verification.

## P1.6-C4 durable brokered fixture-agent dispatch

The worker recognizes one additional exact orchestration value: `controlled_fixture_brokered_agent`. It is a fixture-only, parent-authorized capability: the API request supplies no provider packet, provider identity, model setting, origin, action, or credential. After claim/start, the worker derives B1 identity, approved target/definition binding, fixed fixture origin/policy, action budget, and deadline from immutable durable rows, then creates the server-owned deterministic `FakePlanningProvider` broker. Existing `controlled_fixture_agent` retains the MockPlanner path unchanged.

The adapter receives the current lease/cancellation callbacks and reuses C3 cleanup. A verified independent assertion is the only success condition. Explicit false assertion, planning-budget exhaustion, provider failure, generic automation failure, containment/IPC failure, cancellation, deadline, and lease loss keep distinct non-success semantics; cancellation/deadline/lease precedence remains unchanged. Provider timeout/rate-limit/unavailable results cannot create assertion evidence or application-defect claims.

Brokered attempts reuse append-only `execution_evidence` in the same lease-fenced finalization transaction. The parent accepts only bounded broker-produced provenance: safe provider/model/configuration IDs, deterministic planning request ID, step, latency, and bounded usage counts. It creates `parent.planning_broker` execution-log records; prompts, raw observations, provider responses/errors, keys, and child-supplied provenance are excluded. The evidence sanitizer gained only the corresponding bounded allowlisted identifiers/usage fields.

Real disposable PostgreSQL plus Docker coverage extends the existing fixture-worker acceptance path with brokered successful and failed assertions, parent provenance records, and project-scoped evidence reads. This remains opt-in because it requires the isolated PostgreSQL and rebuilt pinned Docker images. C4 does not add a schema, live Gemini, public target execution, or a new worker/recovery path.

### C4 PostgreSQL deadline-regression repair

The original fixture-worker acceptance test was intentionally a four-job sequential test. C4 appended two brokered jobs with the same 30-second durable deadline. Docker/Chromium startup and execution for the first four could consume that shared window; the fifth brokered job then correctly failed claim eligibility (`deadline_at <= NOW()`), so `process_once()` returned `False`. Existing `controlled_fixture` and `controlled_fixture_agent` behavior was unchanged. The brokered jobs now run in their own two-job PostgreSQL/Docker acceptance test, preserving each test's bounded deadline and validating the new provenance path without weakening claim/deadline logic or extending timeouts.

## P1.6-C5 adversarial evaluation matrix

| Scenario | Security invariant | Enforcing test/control | Result |
| --- | --- | --- | --- |
| Unsupported, cross-origin, forged, extra, malformed, oversized, replayed proposal | No unauthorized browser action reaches execution. | C2 planning and C3 IPC contract tests; strict action/identity/size validation. | Rejected before action dispatch. |
| Prompt-like observation/objective content | Untrusted content cannot alter origin, policy, budget, status, or classification. | Fixed objective vocabulary and structured observation schema omit page text/labels. | Rejected or omitted. |
| Timeout/rate-limit/unavailable/budget exhaustion | No success or assertion failure is fabricated. | Fake-provider category/budget tests; C4 terminal mapping. | Safe non-success category only. |
| Stale/duplicate IPC request or response | One ordered parent-approved action per sequence. | Deterministic request IDs, sequence checks, and C3 IPC tests. | Rejected. |
| Child reports an action not parent-approved | Child cannot manufacture execution history/evidence. | C5 action-summary-to-approved-action correlation regression. | Rejected before final result acceptance. |
| Cancellation, deadline, or lease loss after broker call | Late action/result cannot resume execution. | C3/C4 callbacks; recheck immediately before response write; existing fenced terminal tests. | Container removed or result discarded. |
| Provider provenance/metadata injection | Evidence remains sanitized, bounded, attempt-scoped, and parent-controlled. | Strict provenance shape, evidence sanitizer, durable evidence tests. | Invalid data omitted; no raw prompt/key/content stored. |
| Failed assertion or provider failure | No verified application defect without trusted deterministic evidence. | Existing Phase 0 R01–R06 and C4 evidence/classification tests. | Assertion/provider failure remains non-authoritative for defect claims. |

The deterministic contract/unit cases have been executed in the available host. Docker and PostgreSQL rows require their explicit disposable opt-in environment; they must be reported separately rather than inferred from unit results. Remaining limits: fake-provider calls are synchronous, no live-provider outage behavior has been measured, and this fixture-only path authorizes no public or credentialed target.

## P1.6-D1 Gemini provider adapter

`backend/gemini_provider.py` implements `GeminiPlanningProvider` behind the existing `PlanningBroker` protocol. It is parent-only and is intentionally not wired to `ExecutionWorker`, C3 IPC, Docker, or durable execution. `GEMINI_API_KEY` is read only by the adapter's explicit environment factory; it is never placed in a request, IPC frame, evidence record, container environment, or log.

The dependency is pinned to `google-genai==3.6.1` (Python 3.10+), the current official Google Gen AI SDK release selected at implementation time. The fixture model is configuration-controlled through `AEGISQA_GEMINI_MODEL` but allowlisted to `gemini-2.5-flash-lite`; this compact low-cost model remains the deliberate fixture experiment choice, not an availability guarantee. Optional settings are `AEGISQA_GEMINI_TIMEOUT_SECONDS`, `AEGISQA_GEMINI_MAX_OUTPUT_TOKENS`, `AEGISQA_GEMINI_MAX_INPUT_TOKENS`, and `AEGISQA_GEMINI_MAX_CUMULATIVE_OUTPUT_TOKENS`.

The adapter uses `generate_content` with JSON response MIME type and a strict action-only JSON schema. It supplies a fixed system instruction plus only the C2-sanitized objective, structured observation, recent action outcomes, and remaining budgets. It does not include durable IDs in model context, raw page content, credentials, or expected assertion results. The model returns only `{kind,target,value}`; the adapter reconstructs the identity-bound response and the existing broker performs complete local C2 action/origin validation again.

SDK retry attempts are configured as one; no tools, automatic function calls, streaming, continuation, or retry loop is used. The adapter bounds per-call timeout, output tokens, cumulative input/output accounting when usage metadata is present, response bytes, and interruption checks before/after the call. Safe categories distinguish configuration/authentication, timeout, rate limit, unavailable provider, malformed output, budget exhaustion, and interruption. Provider failures remain non-assertion failures.

Mocked tests cover structured valid action/finish, invalid/multiple/oversized/escalating output, absent configuration, auth/timeout/rate-limit/unavailable mapping, cumulative token exhaustion, interruption, and provenance redaction. D2 must add an explicit durable opt-in mode and live-Gemini acceptance only after deployment egress/cost controls are verified; no live request has been made here.

### D1 dependency compatibility repair

`google-genai==3.6.1` requires `pydantic>=2.12.5,<3.0.0`; the backend pin is now `pydantic==2.12.5`. Existing use is limited to stable Pydantic v2 `BaseModel`, `ConfigDict`, `Field`, `field_validator`, and `model_validator` APIs, so no validation contract change was required. The adapter's SDK usage follows the documented `genai.Client`, `HttpOptions`, `GenerateContentConfig`, JSON response MIME type, and response JSON schema interface; retry attempts remain explicitly one. Resolver/backend execution could not be verified in this host because its Python environment lacks Pydantic and has an unrelated Windows `_overlapped` provider failure. Local Python 3.11 dependency installation and tests remain required.

### D2 JSON-MIME isolation

The one-shot diagnostic established a narrow runtime fact for the configured `gemini-2.5-flash-lite` Developer API v1 account: A (plain text) succeeds, while B returns HTTP 400 before a response. A/B use the same client, model, API version, timeout/retry settings, and literal content; A passes no generation configuration and B passes only `response_mime_type="application/json"`. The deterministic diagnostic test asserts that exact SDK-call delta. This rules out the action schema, system instruction, temperature, token cap, and full AegisQA context as causes of the A/B difference. Official documentation describes JSON structured output generally, but this evidence does not establish a compatible JSON-mode alternative for this exact model/API deployment. Production structured-output behavior is intentionally unchanged: dropping JSON MIME would weaken the response contract. If another live diagnostic is approved, run variant C once to determine whether adding a minimal schema changes the provider result; do not infer that result from A/B.

### D2 validated text-JSON compatibility mode

`AEGISQA_GEMINI_RESPONSE_MODE=validated_text_json` explicitly selects a parent-only compatibility mode for the existing live fixture runner; the default remains `structured_json`. It retains the same model, v1 client, one-attempt retry policy, timeout, token budgets, parent credentials, planning broker, Docker IPC, and independent assertion path, but sends no `response_mime_type`, `response_json_schema`, or SDK-level `system_instruction`. Its compact planner instruction is prepended to the bounded text contents before the planning context. The parent uses Python's strict JSON parser with duplicate-key rejection, then requires one top-level object with no trailing prose/multiple object/fence and applies the existing broker's full identity, action, target, origin, and budget validation. Invalid output fails immediately; there is no repair, fallback, retry, or success inference. The mode records distinct bounded configuration provenance and cannot be selected by a child, API request, or durable job.

The live runner passes its supplied environment independently into both settings validation and `GeminiPlanningProvider.from_environment`; the latter is the provider instance that reaches the SDK. A non-Docker mocked-SDK integration regression exercises that exact live-factory path for each mode and observes the resulting `generate_content` configuration. It proves `validated_text_json` omits both structured-output fields and that an explicit `structured_json` selection retains both. There is no later mode override in the runner. Therefore, a later live 400 while the text-mode variable is supposedly set cannot be attributed to this source path; confirm the variable is present in the Python process that launches the smoke test before changing behavior.

Text-mode invalid responses retain no model text, but now expose one bounded `reason_code`: invalid/missing/oversized text, Markdown rejection, duplicate JSON key, malformed JSON, non-object/shape rejection, or invalid input/output usage. `output_token_limit_exceeded` specifically means the SDK reported more candidate output tokens than the configured per-call cap; it is not inferred from a malformed response. A valid action at the 128-token boundary is accepted in deterministic coverage.

### D3.1 durable Gemini configuration foundation

`AEGISQA_DURABLE_GEMINI_FIXTURE_ENABLED` is a separate default-false, worker-only gate. When true, worker startup validates (without creating a provider) that fixture execution is already enabled, `GEMINI_API_KEY` is available only to the parent, response mode is exactly `validated_text_json`, provider timeout is strictly shorter than the worker lease, and it is strictly below the fixed 30-second fixture ceiling. Future per-attempt dispatch must additionally validate timeout against that immutable job deadline. The public execution request rejects the reserved durable-Gemini mode and any provider/model/response-mode/key/budget selection field; the existing fake brokered mode is unchanged. D3.1 intentionally adds no Gemini worker dispatch, Docker change, or fallback.

### D3.2 durable Gemini worker dispatch

The server-only `ExecutionService.submit_durable_gemini_fixture` binds the exact `controlled_fixture_durable_gemini` mode, scenario, target version, definition version, and deadline into the immutable job snapshot; no public route accepts that mode or provider-selection field. `ExecutionWorker` dispatches only that mode through the existing `run_brokered_agent_fixture` IPC path. It constructs `GeminiPlanningProvider` from already-validated parent settings immediately before execution, supplies an interruption check backed by lease/cancellation/deadline state, and never provides settings, credentials, or provider networking to Docker. The existing fake brokered mode retains its factory/default fake provider. Missing durable settings, invalid deadline combinations, provider/containment errors, cancellation, deadline, lease loss, and stale lease-fenced finalization remain non-successful; there is no fallback or retry.

### D3.3 durable Gemini evidence and recovery

The parent converts only validated broker results into the existing attempt-scoped evidence records. Successful planning retains parent-validated provider/model/configuration identity and bounded per-step provenance. A provider failure (including failure before a broker result exists) retains only `status`, a safe error category, a valid HTTP status when available, and the immutable parent-derived provider identity; provider codes, model text, prompts, credentials, and raw diagnostics are excluded. The existing lease-fenced terminal transaction remains the sole writer of terminal evidence, so cancellation, timeout, or stale ownership cannot commit late success evidence. Classification recovery reads immutable committed evidence only and never reruns Gemini or browser work; manual retries preserve the original immutable durable-mode request while creating a distinct attempt.
