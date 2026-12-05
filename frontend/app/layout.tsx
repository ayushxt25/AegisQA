import type { Metadata } from 'next';
import { AuthShell } from '../components/auth-shell';
import { api, ApiError } from '../lib/api';
import './globals.css';

export const metadata: Metadata = { title: 'AegisQA', description: 'AegisQA workspace' };
export default async function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  let state: 'authenticated' | 'signed_out' | 'unavailable';
  try { await api.me(); state = 'authenticated'; }
  catch (error) { state = error instanceof ApiError && (error.status === 401 || error.status === 403) ? 'signed_out' : 'unavailable'; }
  return <html lang="en"><body><AuthShell state={state}>{children}</AuthShell></body></html>;
}
