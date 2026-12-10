import test from 'node:test';
import assert from 'node:assert/strict';
import { submitProject } from '../lib/project-creation';
import type { Project } from '../lib/contracts';

const project: Project = { id: '01234567-89ab-cdef-0123-456789abcdef', name: 'Example', slug: 'example', status: 'active' };
function data(name: string, slug: string) { const form = new FormData(); form.set('name', name); form.set('slug', slug); return form; }
const statusOf = (error: unknown) => typeof error === 'number' ? error : undefined;

test('submits validated input and returns the created project', async () => {
  let calls = 0;
  const result = await submitProject(data(' Example ', 'example'), async input => { calls++; assert.deepEqual(input, { name: 'Example', slug: 'example' }); return project; }, statusOf);
  assert.equal(calls, 1); assert.deepEqual(result.project, project);
});
test('rejects invalid name and slug before calling API', async () => {
  let calls = 0;
  const result = await submitProject(data('  ', 'Invalid slug'), async () => { calls++; return project; }, statusOf);
  assert.equal(calls, 0); assert.ok(result.state.nameError); assert.ok(result.state.slugError);
});
test('duplicate slug and expired authentication return safe actionable errors', async () => {
  const conflict = await submitProject(data('Example', 'example'), async () => { throw 409; }, statusOf);
  assert.match(conflict.state.slugError!, /already in use/); assert.equal(conflict.project, undefined);
  const unauthorized = await submitProject(data('Example', 'example'), async () => { throw 401; }, statusOf);
  assert.match(unauthorized.state.error!, /sign in again/); assert.equal(unauthorized.project, undefined);
});
test('unexpected failures return a generic error', async () => {
  const result = await submitProject(data('Example', 'example'), async () => { throw new Error('sensitive detail'); }, statusOf);
  assert.equal(result.state.error, 'The project could not be created. Please try again.');
});
