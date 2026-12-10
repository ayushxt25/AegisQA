'use client';

import { useActionState } from 'react';
import { renameAction } from './actions';

export function RenameForm({ projectId, name }: { projectId: string; name: string }) {
  const [state, action, pending] = useActionState(renameAction.bind(null, projectId), { name });
  return <details className="panel"><summary className="row">Edit project name</summary><form action={action} className="project-form" aria-busy={pending}>
    <div className="form-field"><label htmlFor="edit-project-name">Project name</label><input id="edit-project-name" name="name" required maxLength={255} defaultValue={state.name} aria-invalid={!!state.error} aria-describedby="rename-message"/><p id="rename-message" className="form-error" role="status">{state.error || (state.success ? 'Project name updated.' : '')}</p></div>
    <button className="button" disabled={pending}>{pending ? 'Saving…' : 'Save name'}</button>
  </form></details>;
}
