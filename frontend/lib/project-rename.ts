export type RenameState = { name: string; error?: string; success?: boolean };

export async function submitRename(form: FormData, update: (name: string) => Promise<unknown>, statusOf: (error: unknown) => number | undefined): Promise<RenameState> {
  const value = form.get('name');
  const name = typeof value === 'string' ? value.trim() : '';
  if (!name || Array.from(name).length > 255) return { name, error: 'Enter a name between 1 and 255 characters.' };
  try { await update(name); return { name, success: true }; }
  catch (error) {
    const status = statusOf(error);
    return { name, error: status === 401 ? 'Your session has expired. Please sign in again.' : status === 403 || status === 404 ? 'You do not have permission to edit this project.' : status === 422 ? 'Enter a valid project name.' : 'Could not update the project name. Please try again.' };
  }
}
