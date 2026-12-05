export interface CallbackSteps<Config, Transaction, Tokens, Session, Response> {
  transaction(): Promise<Transaction> | Transaction;
  discovery(): Promise<Config>;
  grant(config: Config, transaction: Transaction): Promise<Tokens>;
  validateTokens(tokens: Tokens): Promise<void> | void;
  verifyBackend(tokens: Tokens): Promise<number>;
  verifySubject(tokens: Tokens): Promise<void> | void;
  createSession(tokens: Tokens): Promise<Session>;
  success(session: Session): Promise<Response> | Response;
  failure(): Response;
}
export function runCallback<Config, Transaction, Tokens, Session, Response>(steps: CallbackSteps<Config, Transaction, Tokens, Session, Response>, log?: (message: string) => void): Promise<Response>;
