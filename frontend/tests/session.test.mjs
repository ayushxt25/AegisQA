import test from 'node:test';
import assert from 'node:assert/strict';
import { sessionKey, sessionHash, validSessionId, sealToken, openToken } from '../lib/session-crypto.mjs';
test('session tokens are encrypted with authenticated random nonces', () => {
  const key = sessionKey('ab'.repeat(32));
  const first = sealToken('private bearer token', key);
  assert.notEqual(first, sealToken('private bearer token', key));
  assert.equal(openToken(first, key), 'private bearer token');
  const modified = Buffer.from(first, 'base64url'); modified[28] ^= 1;
  assert.throws(() => openToken(modified.toString('base64url'), key));
  assert.throws(() => sessionKey('bad'));
});
test('opaque session identifiers are validated and stored as hashes', () => {
  const id = 'a'.repeat(43);
  assert.equal(validSessionId(id), true);
  assert.equal(validSessionId('../bad'), false);
  assert.notEqual(sessionHash(id), id);
});
