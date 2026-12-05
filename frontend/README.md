# AegisQA frontend

For a Windows Keycloak and PostgreSQL development setup, see [local authentication setup](../dev/auth/README.md).

The frontend uses OIDC authorization code with PKCE, state and nonce. FastAPI validates the access JWT through `/v1/me` before a session is created; every resource request still goes through FastAPI RBAC. The browser receives only an opaque HTTP-only session cookie. Access tokens are AES-256-GCM encrypted in PostgreSQL. Local sessions expire after the provider's `expires_in` duration or one hour, whichever is shorter; FastAPI independently checks the token's expiry. Sign in again after expiry. Logout deletes the local server session; it does not end the provider's SSO session or revoke the access token.

Local verification reported successful Keycloak login, user provisioning, authenticated and signed-out views, application logout and repeat login. The earlier intermittent `token_invalid` cause is unconfirmed. A workspace layout already rendered in an open browser may remain visible until refresh after session expiry; protected data still requires server-side authorization. Remote-target execution remains disabled.

Register a confidential OIDC web client with authorization-code flow, S256 PKCE and the exact callback `<AEGISQA_APP_URL>/auth/callback`. Configure the provider to issue an RS256 JWT access token for the FastAPI audience, containing `iss`, `aud`, `sub`, `exp`, `email` and `email_verified: true`, and an ID token with the same subject. Some providers need custom claims or an API/resource configuration; opaque access tokens do not work. Match the issuer, audience and JWKS URL with FastAPI settings.

Set these server-only environment variables (never `NEXT_PUBLIC_`):

- `AEGISQA_APP_URL`: exact frontend origin, HTTPS in production.
- `AEGISQA_API_URL`: FastAPI origin, HTTPS except localhost.
- `AEGISQA_OIDC_ISSUER`, `AEGISQA_OIDC_CLIENT_ID`, `AEGISQA_OIDC_CLIENT_SECRET`, `AEGISQA_OIDC_AUDIENCE`: provider and API audience.
- `AEGISQA_SESSION_DATABASE_URL`: PostgreSQL session store; use a least-privilege role and encrypted transport in production.
- `AEGISQA_SESSION_ENCRYPTION_KEY`: 32 cryptographically random bytes encoded as 64 hex characters, stored as a server secret. Rotating it invalidates existing sessions.

Apply [session-schema.sql](session-schema.sql) explicitly to the session database before startup. Arrange periodic deletion of expired rows (`DELETE FROM aegisqa_web_sessions WHERE expires_at < now()`) through your database operations process. Protect the encryption key separately from the session database. Run `npm ci`, then `npm run dev`; verify with `npm test`, `npm run lint`, `npm run typecheck`, and `npm run build`. The UI remains read-only and does not enable remote execution.
