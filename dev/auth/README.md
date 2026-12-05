# Local OIDC and session setup (Windows)

This is a development-only, loopback-bound Keycloak. It uses its own Docker volume and HTTPS, and does not manage or mount `aegisqa-postgres` or its volume. PostgreSQL remains the existing instance on `127.0.0.1:5433`; Keycloak's local development database is separate. Do not use `start-dev`, its data, or these credentials in production. Never run `docker-compose down -v` against existing data.

Prerequisites: Docker Desktop, PowerShell, Node, Python environment with backend dependencies, PostgreSQL client tools (`psql`, `createdb`) and [mkcert](https://github.com/FiloSottile/mkcert). Docker must be able to read the local TLS directory. Windows Node/Python cryptographic/network initialization has previously failed on this machine; verify `npm --version` and `python -c "import asyncio"` before proceeding.

1. From the repository root, create a local certificate and a private environment file. `mkcert -install` adds a development root CA to your trust store; protect its private key, and never copy `rootCA-key.pem` into the repository or container.

   ```powershell
   Set-Location C:\Users\ayush\Documents\Projects\AegisQA
   New-Item -ItemType Directory -Force dev/auth/local/tls | Out-Null
   mkcert -install
   mkcert -cert-file dev/auth/local/tls/localhost.pem -key-file dev/auth/local/tls/localhost-key.pem localhost
   Copy-Item dev/auth/env.example.ps1 dev/auth/local/env.ps1
   notepad dev/auth/local/env.ps1
   ```

   Fill every placeholder with local development values. Use existing backend database credentials, a separate session database/user, and a new random 32-byte encryption key encoded as 64 hex characters. Passwords in database URLs must be percent-encoded. Restrict permissions on `dev/auth/local`; it contains secrets. The bootstrap password only initializes Keycloak's first administrator; it does not reset an existing administrator.

   For example, generate a key in the process environment with the following commands and place its value into the protected local environment file without printing or sharing it:

   ```powershell
   $aegisKeyBytes = New-Object byte[] 32
   [System.Security.Cryptography.RandomNumberGenerator]::Fill($aegisKeyBytes)
   $env:AEGISQA_SESSION_ENCRYPTION_KEY = -join ($aegisKeyBytes | ForEach-Object { $_.ToString('x2') })
   ```

   This uses a PowerShell/.NET version with `RandomNumberGenerator.Fill`. Ensure the same key is available after restarting the frontend; do not overwrite it on every start.

2. Load the settings and start Keycloak only:

   ```powershell
   . .\dev\auth\local\env.ps1
   docker-compose -f dev/auth/compose.yaml up -d
   Invoke-RestMethod https://localhost:8443/realms/master/.well-known/openid-configuration | Select-Object issuer
   ```

   Open `https://localhost:8443/admin/` and sign in with the local bootstrap administrator. Confirm your browser trusts the certificate. `NODE_EXTRA_CA_CERTS` makes Node trust the mkcert CA; `SSL_CERT_FILE` makes Python trust that CA for this local process. For unrelated HTTPS hosts, use an appropriate combined trusted CA bundle instead. Do not disable TLS verification.

3. In Keycloak create realm `aegisqa-dev` and OIDC client `aegisqa-web`. Enable **Client authentication** and **Standard flow**; set PKCE challenge method to **S256**, and Valid redirect URIs to exactly `http://localhost:3000/auth/callback`. Set client authentication to client secret and copy its generated secret into `env.ps1`. Disable unnecessary flows. Ensure `client_secret_post` is accepted.

   Under the client's dedicated scope, add an **Audience** mapper with custom audience `aegisqa-api` and access-token inclusion enabled. Ensure the `email` scope's email and email-verified mappers include claims in the access token. Create a development user with email and mark it verified after verifying the address. The token must be RS256 and contain `iss`, `aud`, `sub`, `exp`, `email`, and boolean `email_verified=true`; the ID token must have the same `sub`. The UI sends an `audience` parameter, but Keycloak's audience mapper—not that parameter—ensures the JWT audience. Set realm signing to RS256. Keycloak's issuer must be exactly `https://localhost:8443/realms/aegisqa-dev` and JWKS must match the template.

4. Provision a **new** empty session database on the existing PostgreSQL server, with a dedicated least-privilege role. Have the PostgreSQL administrator create the role with a development password and supply its connection details privately. Verify the name is unused before creating it; do not drop or recreate an existing database. For example, with administrator credentials configured through `PGUSER`/`PGPASSWORD` in this terminal and the already-created role `aegisqa_web`:

   ```powershell
   psql -h 127.0.0.1 -p 5433 -d postgres -c "SELECT datname FROM pg_database WHERE datname = 'aegisqa_web_sessions';"
   createdb -h 127.0.0.1 -p 5433 -U $env:PGUSER -O aegisqa_web aegisqa_web_sessions
   . .\dev\auth\local\env.ps1
   psql "$env:AEGISQA_SESSION_DATABASE_URL" -v ON_ERROR_STOP=1 -f frontend/session-schema.sql
   ```

   Only run `createdb` if the query returns zero rows. The session role must own its new database (or have permission to create the table) and have SELECT/INSERT/DELETE on the session table. Confirm `AEGISQA_DATABASE_URL` points to the existing, already-migrated backend DB. If that DB is not yet migrated, review the repository's Alembic instructions and back it up before applying migrations; this setup does not run them. Periodically delete expired rows via a planned maintenance process.

5. Open two PowerShell terminals in the repository root, load `env.ps1` in **each**, then start:

   ```powershell
   . .\dev\auth\local\env.ps1
   .\.venv\Scripts\python.exe -m uvicorn backend.app:create_app --factory --host 127.0.0.1 --port 8000
   ```

   ```powershell
   . .\dev\auth\local\env.ps1
   Set-Location frontend
   npm ci
   npm run dev
   ```

6. Visit `http://localhost:3000`, select **Sign in**, and authenticate as the verified Keycloak user. Expect a return to the dashboard. An empty project list is normal for a user without memberships. Sign out and confirm the dashboard again requires sign-in. A repeat sign-in may reuse Keycloak SSO: logout deletes only the local session. Test a user without membership against a project and expect the backend's safe 404. Never paste tokens into logs or browser JavaScript.

Troubleshooting: a Keycloak certificate error means the CA is not trusted by the browser, Node, or Python. Callback failure may also mean wrong issuer, audience, client secret, missing JWT email claims, unverified email, subject mismatch, inaccessible session DB, or an unmigrated backend DB. Check both server logs without exposing tokens. Sessions expire at token expiry or one hour; no refresh token is stored. Execution remains fixture-only.
