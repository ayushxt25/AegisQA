import test from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemberError, MemberList } from '../app/projects/[projectId]/members/member-list';

test('shows member UUIDs, roles and active and revoked status', () => {
  const html = renderToStaticMarkup(<MemberList members={[
    { id: '1', user_id: 'user-a', role: 'administrator', created_at: '', revoked_at: null },
    { id: '2', user_id: 'user-b', role: 'reviewer', created_at: '', revoked_at: '2026-01-01' },
  ]}/>);
  for (const text of ['user-a', 'administrator', 'Active', 'user-b', 'reviewer', 'Revoked']) assert.ok(html.includes(text));
});
test('shows an empty state', () => {
  assert.match(renderToStaticMarkup(<MemberList members={[]}/>), /No memberships found/);
});
test('explains denied, expired, missing and unexpected errors', () => {
  for (const [status, message] of [[401, /session has expired/], [403, /administrators/], [404, /not found/], [500, /try again/]] as const) {
    assert.match(renderToStaticMarkup(<MemberError status={status}/>), message);
  }
});
