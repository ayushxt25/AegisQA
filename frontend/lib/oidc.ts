import 'server-only';
import * as oidc from 'openid-client';
import { apiOrigin } from './api-url.mjs';

function required(name: string) { const value = process.env[name]; if (!value) throw new Error(`${name} is not configured`); return value; }
export function appOrigin() { const url = apiOrigin(required('AEGISQA_APP_URL')); if (url.pathname !== '/' || url.search || url.hash) throw new Error('Invalid app URL'); return url.origin; }
export const callbackUrl = () => `${appOrigin()}/auth/callback`;
export const secureCookie = () => new URL(appOrigin()).protocol === 'https:';
export async function oidcConfig() {
  const issuer = apiOrigin(required('AEGISQA_OIDC_ISSUER'));
  return oidc.discovery(issuer, required('AEGISQA_OIDC_CLIENT_ID'), required('AEGISQA_OIDC_CLIENT_SECRET'));
}
export function audience() { return required('AEGISQA_OIDC_AUDIENCE'); }
