-- Apply explicitly to the frontend session database before starting the app.
CREATE TABLE aegisqa_web_sessions (
    session_hash text PRIMARY KEY,
    encrypted_token text NOT NULL,
    expires_at timestamptz NOT NULL
);
CREATE INDEX aegisqa_web_sessions_expiry ON aegisqa_web_sessions (expires_at);
