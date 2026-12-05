import 'server-only';
import { sessionToken } from './session';
import type { CurrentUser, Definition, Evidence, Execution, Finding, Page, Project, Target } from './contracts';
import { apiOrigin, resourceId } from './api-url.mjs';

export class ApiError extends Error {
  constructor(public status: number) { super(status === 401 ? 'Authentication required' : status === 403 ? 'Access denied' : 'Unable to load data'); }
}
async function get<T>(path: string): Promise<T> {
  const token = await sessionToken();
  if (!token) throw new ApiError(401);
  const base = process.env.AEGISQA_API_URL;
  if (!base) throw new Error('API endpoint is not configured');
  const url = apiOrigin(base);
  const response = await fetch(new URL(path, url), { headers: { Authorization: `Bearer ${token}`, Accept: 'application/json' }, cache: 'no-store', redirect: 'error' });
  if (!response.ok) throw new ApiError(response.status);
  return response.json() as Promise<T>;
}
const id = resourceId;
const query = (cursor?: string) => cursor ? `?cursor=${encodeURIComponent(cursor)}` : '';
export const api = {
  me: () => get<CurrentUser>('/v1/me'),
  projects: (cursor?: string) => get<Page<Project>>(`/v1/projects${query(cursor)}`),
  project: (project: string) => get<Project>(`/v1/projects/${id(project)}`),
  targets: (project: string, cursor?: string) => get<Page<Target>>(`/v1/projects/${id(project)}/targets${query(cursor)}`),
  definitions: (project: string, cursor?: string) => get<Page<Definition>>(`/v1/projects/${id(project)}/test-definitions${query(cursor)}`),
  executions: (project: string, cursor?: string) => get<Page<Execution>>(`/v1/projects/${id(project)}/executions${query(cursor)}`),
  findings: (project: string, cursor?: string) => get<Page<Finding>>(`/v1/projects/${id(project)}/findings${query(cursor)}`),
  evidence: (project: string, job: string, attempt: string, cursor?: string) => get<Page<Evidence>>(`/v1/projects/${id(project)}/executions/${id(job)}/attempts/${id(attempt)}/evidence${query(cursor)}`),
};
