'use server';

import { revalidatePath } from 'next/cache';
import { api, ApiError } from '../../../lib/api';
import { resourceId } from '../../../lib/api-url.mjs';
import { submitRename, type RenameState } from '../../../lib/project-rename';

export async function renameAction(projectId: string, _previous: RenameState, form: FormData): Promise<RenameState> {
  const result = await submitRename(form, name => api.renameProject(projectId, name), error => error instanceof ApiError ? error.status : undefined);
  if (result.success) revalidatePath(`/projects/${resourceId(projectId)}`);
  return result;
}
