import type { Project } from './contracts';

export type ProjectFormState = { error?: string; nameError?: string; slugError?: string; name: string; slug: string };
export const initialProjectState: ProjectFormState = { name: '', slug: '' };
type Result = { state: ProjectFormState; project?: Project };

export async function submitProject(form: FormData, create: (input: { name: string; slug: string }) => Promise<Project>, statusOf: (error: unknown) => number | undefined): Promise<Result> {
  const rawName = form.get('name'); const rawSlug = form.get('slug');
  const name = typeof rawName === 'string' ? rawName.trim() : '';
  const slug = typeof rawSlug === 'string' ? rawSlug.trim() : '';
  const state: ProjectFormState = { name, slug };
  if (!name || Array.from(name).length > 255) state.nameError = 'Enter a name between 1 and 255 characters.';
  if (!/^[a-z0-9][a-z0-9-]{0,62}$/.test(slug)) state.slugError = 'Use 1–63 lowercase letters, numbers or hyphens, starting with a letter or number.';
  if (state.nameError || state.slugError) return { state };
  try { return { state, project: await create({ name, slug }) }; }
  catch (error) {
    const status = statusOf(error);
    if (status === 409) state.slugError = 'This slug is already in use. Choose another.';
    else if (status === 401 || status === 403) state.error = 'Your session has expired or you do not have access. Please sign in again.';
    else if (status === 422) state.error = 'The project could not be validated. Check the name and slug.';
    else state.error = 'The project could not be created. Please try again.';
    return { state };
  }
}
