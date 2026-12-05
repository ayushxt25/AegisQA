import { NextResponse } from 'next/server';
import * as oidc from 'openid-client';
import { audience, callbackUrl, oidcConfig, secureCookie } from '../../../lib/oidc';

export async function GET() {
  try {
    const config = await oidcConfig();
    const verifier = oidc.randomPKCECodeVerifier(); const state = oidc.randomState(); const nonce = oidc.randomNonce();
    const target = oidc.buildAuthorizationUrl(config, { redirect_uri: callbackUrl(), scope: 'openid profile email', audience: audience(), code_challenge: await oidc.calculatePKCECodeChallenge(verifier), code_challenge_method: 'S256', state, nonce });
    const response = NextResponse.redirect(target);
    response.cookies.set('aegisqa_oidc', JSON.stringify({ verifier, state, nonce }), { httpOnly: true, secure: secureCookie(), sameSite: 'lax', path: '/auth/callback', maxAge: 300 });
    response.headers.set('Cache-Control', 'no-store');
    return response;
  } catch { return new NextResponse('Authentication is unavailable. Contact your administrator.', { status: 503, headers: { 'Cache-Control': 'no-store' } }); }
}
