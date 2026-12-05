import test from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { AuthShell } from '../components/auth-shell';

test('authenticated workspace renders its navigation and content', () => {
  const html = renderToStaticMarkup(<AuthShell state="authenticated"><p>Project content</p></AuthShell>);
  assert.match(html, /Main navigation/);
  assert.match(html, /Sign out/);
  assert.match(html, /Project content/);
  assert.doesNotMatch(html, /Sign in to your workspace/);
});

for (const state of ['signed_out', 'unavailable'] as const) test(`${state} hides workspace content and controls`, () => {
  const html = renderToStaticMarkup(<AuthShell state={state}><p>Private content</p></AuthShell>);
  assert.doesNotMatch(html, /Main navigation|Sign out|Private content/);
  assert.match(html, state === 'signed_out' ? /Sign in to your workspace/ : /Workspace unavailable/);
  if (state === 'signed_out') assert.match(html, /href="\/auth\/login"/);
});
