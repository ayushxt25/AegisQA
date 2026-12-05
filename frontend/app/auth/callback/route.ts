import { NextRequest, NextResponse } from 'next/server';
import * as oidc from 'openid-client';
import { apiOrigin } from '../../../lib/api-url.mjs';
import { runCallback } from '../../../lib/callback-flow.mjs';
import { appOrigin, callbackUrl, oidcConfig, secureCookie } from '../../../lib/oidc';
import { createSession, sessionCookie } from '../../../lib/session';

export async function GET(request: NextRequest) {
  return runCallback({
    transaction() {
      const stored = JSON.parse(request.cookies.get('aegisqa_oidc')?.value ?? 'null');
      if (!stored || typeof stored.verifier !== 'string' || typeof stored.state !== 'string' || typeof stored.nonce !== 'string') throw new Error('Invalid transaction');
      const current = new URL(callbackUrl()); current.search = request.nextUrl.search;
      if (current.searchParams.getAll('state').length !== 1 || current.searchParams.get('state') !== stored.state) throw new Error('Invalid state');
      return { stored, current };
    },
    discovery: oidcConfig,
    grant(config, { stored, current }) {
      return oidc.authorizationCodeGrant(config, current, { pkceCodeVerifier: stored.verifier, expectedState: stored.state, expectedNonce: stored.nonce, idTokenExpected: true });
    },
    validateTokens(tokens) {
      if (!tokens.access_token || !tokens.expires_in || tokens.expires_in <= 0) throw new Error('Invalid token response');
    },
    async verifyBackend(tokens) {
      if (!process.env.AEGISQA_API_URL) throw new Error('API not configured');
      const response = await fetch(new URL('/v1/me', apiOrigin(process.env.AEGISQA_API_URL)), { headers: { Authorization: `Bearer ${tokens.access_token}` }, cache: 'no-store', redirect: 'error' });
      return response.ok ? 200 : response.status;
    },
    verifySubject(tokens) {
      const parts = tokens.access_token.split('.');
      if (parts.length !== 3) throw new Error('Invalid access token');
      const claims = JSON.parse(Buffer.from(parts[1], 'base64url').toString('utf8')) as { sub?: unknown };
      if (typeof claims.sub !== 'string' || claims.sub !== tokens.claims()?.sub) throw new Error('Invalid subject');
    },
    async createSession(tokens) { const lifetime = Math.min(tokens.expires_in!, 3600); return { id: await createSession(tokens.access_token, lifetime), lifetime }; },
    success(session) {
      const response = NextResponse.redirect(new URL('/', appOrigin()));
      response.cookies.set(sessionCookie, session.id, { httpOnly: true, secure: secureCookie(), sameSite: 'lax', path: '/', maxAge: session.lifetime });
      response.cookies.set('aegisqa_oidc', '', { httpOnly: true, secure: secureCookie(), sameSite: 'lax', path: '/auth/callback', maxAge: 0 });
      response.headers.set('Cache-Control', 'no-store'); response.headers.set('Referrer-Policy', 'no-referrer');
      return response;
    },
    failure() {
      const response = new NextResponse('Sign-in could not be completed. Please try again or contact your administrator.', { status: 401, headers: { 'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer' } });
      response.cookies.set('aegisqa_oidc', '', { httpOnly: true, secure: secureCookie(), sameSite: 'lax', path: '/auth/callback', maxAge: 0 });
      return response;
    },
  });
}
