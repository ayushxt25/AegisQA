'use server';

import { redirect } from 'next/navigation';
import { api, ApiError } from '../../../lib/api';
import { resourceId } from '../../../lib/api-url.mjs';
import { submitProject, type ProjectFormState } from '../../../lib/project-creation';

export async function createProjectAction(_previous: ProjectFormState, form: FormData): Promise<ProjectFormState> {
  const result = await submitProject(form, api.createProject, error => error instanceof ApiError ? error.status : undefined);
  if (result.project) {
    let id: string;
    try { id = resourceId(result.project.id); }
    catch { return { ...result.state, error: 'The project was created, but its detail page is unavailable. Check your project list.' }; }
    redirect(`/projects/${id}`);
  }
  return result.state;
}
