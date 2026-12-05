import { createCipheriv, createDecipheriv, createHash, randomBytes } from 'node:crypto';
export function sessionKey(value) {
  if (!/^[a-fA-F0-9]{64}$/.test(value)) throw new Error('Session encryption key is not configured');
  return Buffer.from(value, 'hex');
}
export function sessionHash(id) { return createHash('sha256').update(id).digest('hex'); }
export function validSessionId(id) { return typeof id === 'string' && /^[A-Za-z0-9_-]{43}$/.test(id); }
export function sealToken(token, key) {
  const iv = randomBytes(12); const cipher = createCipheriv('aes-256-gcm', key, iv);
  const ciphertext = Buffer.concat([cipher.update(token, 'utf8'), cipher.final()]);
  return Buffer.concat([iv, cipher.getAuthTag(), ciphertext]).toString('base64url');
}
export function openToken(data, key) {
  const bytes = Buffer.from(data, 'base64url');
  const cipher = createDecipheriv('aes-256-gcm', key, bytes.subarray(0, 12));
  cipher.setAuthTag(bytes.subarray(12, 28));
  return Buffer.concat([cipher.update(bytes.subarray(28)), cipher.final()]).toString('utf8');
}
