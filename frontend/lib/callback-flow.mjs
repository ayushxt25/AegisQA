// All logged values are fixed strings. Never log exceptions or request data.
export async function runCallback(steps, log = console.error) {
  let stage = 'transaction';
  let category = 'invalid_transaction';
  try {
    const transaction = await steps.transaction();
    stage = 'oidc_discovery'; category = 'configuration_or_provider_unavailable';
    const config = await steps.discovery();
    stage = 'authorization_grant'; category = 'validation_or_exchange_failed';
    const tokens = await steps.grant(config, transaction);
    stage = 'token_response'; category = 'invalid_token_response';
    await steps.validateTokens(tokens);
    stage = 'backend_authentication'; category = 'backend_unavailable';
    const status = await steps.verifyBackend(tokens);
    if (status !== 200) {
      category = status === 401 ? 'backend_unauthorized' : status === 403 ? 'backend_forbidden' : status >= 500 ? 'backend_server_error' : 'backend_rejected';
      throw new Error('Backend verification failed');
    }
    stage = 'subject_check'; category = 'invalid_or_mismatched_subject';
    await steps.verifySubject(tokens);
    stage = 'session_storage'; category = 'session_storage_failed';
    const session = await steps.createSession(tokens);
    stage = 'response'; category = 'response_failed';
    return await steps.success(session);
  } catch (error) {
    if (stage === 'authorization_grant') {
      const code = error && typeof error === 'object' ? error.code : undefined;
      if (code === 'OAUTH_JWT_TIMESTAMP_CHECK_FAILED' || code === 'OAUTH_JWT_CLAIM_COMPARISON_FAILED') category = 'oidc_token_validation_failed';
      else if (code === 'OAUTH_RESPONSE_BODY_ERROR') category = 'token_endpoint_rejected';
      else if (code === 'OAUTH_AUTHORIZATION_RESPONSE_ERROR') category = 'authorization_response_rejected';
      else if (code === 'OAUTH_TIMEOUT') category = 'provider_timeout';
    }
    log(JSON.stringify({ event: 'oidc_callback_failed', stage, category }));
    return steps.failure();
  }
}
