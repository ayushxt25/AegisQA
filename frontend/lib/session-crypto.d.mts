export function sessionKey(value: string): Buffer;
export function sessionHash(id: string): string;
export function validSessionId(id: unknown): id is string;
export function sealToken(token: string, key: Buffer): string;
export function openToken(data: string, key: Buffer): string;
