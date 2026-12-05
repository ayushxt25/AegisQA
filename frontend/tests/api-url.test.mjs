import test from 'node:test';
import assert from 'node:assert/strict';
import { apiOrigin, resourceId } from '../lib/api-url.mjs';

test('API endpoints require HTTPS except loopback development', () => {
  assert.equal(apiOrigin('https://api.example.test').hostname, 'api.example.test');
  assert.equal(apiOrigin('http://localhost:8000').hostname, 'localhost');
  assert.throws(() => apiOrigin('http://api.example.test'));
  assert.throws(() => apiOrigin('https://user:password@api.example.test'));
});
test('resource paths accept UUIDs and reject path traversal', () => {
  assert.equal(resourceId('01234567-89ab-cdef-0123-456789abcdef'), '01234567-89ab-cdef-0123-456789abcdef');
  assert.throws(() => resourceId('../projects'));
});
