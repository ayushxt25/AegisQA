# Copy to local/env.ps1 and replace placeholders. Never commit that file.
$env:AEGISQA_ENVIRONMENT = 'development'
$env:AEGISQA_KEYCLOAK_ADMIN_USER = '<local-admin-name>'
$env:AEGISQA_KEYCLOAK_ADMIN_PASSWORD = '<local-admin-password>'
$env:AEGISQA_OIDC_ISSUER = 'https://localhost:8443/realms/aegisqa-dev'
$env:AEGISQA_OIDC_JWKS_URL = 'https://localhost:8443/realms/aegisqa-dev/protocol/openid-connect/certs'
$env:AEGISQA_OIDC_AUDIENCE = 'aegisqa-api'
$env:AEGISQA_OIDC_CLIENT_ID = 'aegisqa-web'
$env:AEGISQA_OIDC_CLIENT_SECRET = '<keycloak-client-secret>'
$env:AEGISQA_APP_URL = 'http://localhost:3000'
$env:AEGISQA_API_URL = 'http://127.0.0.1:8000'
# Replace database names and URL-encode credentials; do not expose these URLs.
$env:AEGISQA_DATABASE_URL = 'postgresql+psycopg://<backend-user>:<url-encoded-password>@127.0.0.1:5433/<existing-backend-db>'
$env:AEGISQA_SESSION_DATABASE_URL = 'postgresql://<session-user>:<url-encoded-password>@127.0.0.1:5433/aegisqa_web_sessions'
$env:AEGISQA_SESSION_ENCRYPTION_KEY = '<32-random-bytes-as-64-hex-characters>'
# mkcert root public certificate only; never use or share rootCA-key.pem.
$env:NODE_EXTRA_CA_CERTS = Join-Path (mkcert -CAROOT) 'rootCA.pem'
$env:SSL_CERT_FILE = $env:NODE_EXTRA_CA_CERTS
