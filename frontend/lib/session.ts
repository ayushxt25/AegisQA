import 'server-only';
import { randomBytes } from 'node:crypto';
import { cookies } from 'next/headers';
import { Pool } from 'pg';
import { sessionKey, sessionHash, validSessionId, sealToken, openToken } from './session-crypto.mjs';

const globalPool = globalThis as typeof globalThis & { aegisSessionPool?: Pool };
function pool() {
  if (!process.env.AEGISQA_SESSION_DATABASE_URL) throw new Error('Session database is not configured');
  return globalPool.aegisSessionPool ??= new Pool({ connectionString: process.env.AEGISQA_SESSION_DATABASE_URL, max: 5 });
}
function key() {
  return sessionKey(process.env.AEGISQA_SESSION_ENCRYPTION_KEY ?? '');
}
export const sessionCookie = 'aegisqa_session';
export async function createSession(token: string, lifetime: number) {
  const id = randomBytes(32).toString('base64url');
  await pool().query('INSERT INTO aegisqa_web_sessions (session_hash, encrypted_token, expires_at) VALUES ($1, $2, now() + $3 * interval \'1 second\')', [sessionHash(id), sealToken(token, key()), lifetime]);
  return id;
}
export async function sessionToken() {
  const id = (await cookies()).get(sessionCookie)?.value;
  if (!validSessionId(id)) return null;
  const result = await pool().query('SELECT encrypted_token FROM aegisqa_web_sessions WHERE session_hash = $1 AND expires_at > now()', [sessionHash(id)]);
  return result.rows.length ? openToken(result.rows[0].encrypted_token as string, key()) : null;
}
export async function deleteSession(id: string | undefined) {
  if (validSessionId(id)) await pool().query('DELETE FROM aegisqa_web_sessions WHERE session_hash = $1', [sessionHash(id)]);
}
