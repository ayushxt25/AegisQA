import test from 'node:test';
import assert from 'node:assert/strict';
import { runCallback } from '../lib/callback-flow.mjs';

const cases = [
  ['transaction', 'transaction', 'invalid_transaction'],
  ['discovery', 'oidc_discovery', 'configuration_or_provider_unavailable'],
  ['grant', 'authorization_grant', 'validation_or_exchange_failed'],
  ['validateTokens', 'token_response', 'invalid_token_response'],
  ['verifyBackend', 'backend_authentication', 'backend_unavailable'],
  ['verifySubject', 'subject_check', 'invalid_or_mismatched_subject'],
  ['createSession', 'session_storage', 'session_storage_failed'],
  ['success', 'response', 'response_failed'],
];
function steps() { return { transaction: () => ({}), discovery: async () => ({}), grant: async () => ({}), validateTokens: () => {}, verifyBackend: async () => 200, verifySubject: () => {}, createSession: async () => ({}), success: () => 'success', failure: () => 'failure' }; }
for (const [method, stage, category] of cases) test(`sanitizes ${stage} failure`, async () => {
  const actions = steps(); const logs = [];
  actions[method] = () => { throw new Error('secret token cookie code https://private.example?code=secret'); };
  assert.equal(await runCallback(actions, line => logs.push(line)), 'failure');
  assert.deepEqual(logs.map(JSON.parse), [{ event: 'oidc_callback_failed', stage, category }]);
});
for (const [status, category] of [[401, 'backend_unauthorized'], [403, 'backend_forbidden'], [503, 'backend_server_error'], [404, 'backend_rejected']]) test(`categorizes backend ${status}`, async () => {
  const actions = steps(); const logs = []; actions.verifyBackend = async () => status;
  assert.equal(await runCallback(actions, line => logs.push(line)), 'failure');
  assert.deepEqual(JSON.parse(logs[0]), { event: 'oidc_callback_failed', stage: 'backend_authentication', category });
});
test('success produces no failure log', async () => { const logs = []; assert.equal(await runCallback(steps(), line => logs.push(line)), 'success'); assert.deepEqual(logs, []); });
test('only known grant error codes affect the safe category', async () => {
  for (const [code, category] of [['OAUTH_JWT_CLAIM_COMPARISON_FAILED', 'oidc_token_validation_failed'], ['OAUTH_RESPONSE_BODY_ERROR', 'token_endpoint_rejected'], ['secret-code', 'validation_or_exchange_failed']]) {
    const actions = steps(); const logs = [];
    actions.grant = async () => { throw Object.assign(new Error('secret'), { code }); };
    assert.equal(await runCallback(actions, line => logs.push(line)), 'failure');
    assert.deepEqual(JSON.parse(logs[0]), { event: 'oidc_callback_failed', stage: 'authorization_grant', category });
  }
});
