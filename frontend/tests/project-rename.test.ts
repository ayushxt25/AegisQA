import test from 'node:test';
import assert from 'node:assert/strict';
import { submitRename } from '../lib/project-rename';

function data(name: string) { const form = new FormData(); form.set('name', name); return form; }
const status = (error: unknown) => typeof error === 'number' ? error : undefined;
test('trims and saves a name', async () => {
  const result = await submitRename(data(' New '), async name => { assert.equal(name, 'New'); }, status);
  assert.equal(result.success, true);
});
test('rejects invalid names without submitting', async () => {
  for (const name of ['   ', 'x'.repeat(256)]) {
    const result = await submitRename(data(name), async () => { throw new Error('called'); }, status);
    assert.match(result.error!, /between/);
  }
});
test('reports authorization and expired session', async () => {
  for (const [code, message] of [[403, /permission/], [401, /expired/]] as const) {
    const result = await submitRename(data('Name'), async () => { throw code; }, status);
    assert.match(result.error!, message);
  }
});
