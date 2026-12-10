'use client';

import { useActionState } from 'react';
import { createProjectAction } from './actions';
import { initialProjectState } from '../../../lib/project-creation';

export function ProjectForm() {
  const [state, action, pending] = useActionState(createProjectAction, initialProjectState);
  return <form action={action} className="project-form" aria-busy={pending}>
    <div className="form-field"><label htmlFor="project-name">Project name</label><input id="project-name" name="name" required maxLength={255} defaultValue={state.name} aria-invalid={!!state.nameError} aria-describedby={state.nameError ? 'name-error' : undefined} /><p className="form-error" id="name-error" aria-live="polite">{state.nameError}</p></div>
    <div className="form-field"><label htmlFor="project-slug">Slug</label><input id="project-slug" name="slug" required maxLength={63} pattern="[a-z0-9][a-z0-9-]*" defaultValue={state.slug} aria-invalid={!!state.slugError} aria-describedby="slug-help slug-error" /><p className="form-help" id="slug-help">Lowercase letters, numbers and hyphens; start with a letter or number.</p><p className="form-error" id="slug-error" aria-live="polite">{state.slugError}</p></div>
    {state.error && <div className="form-error" role="alert">{state.error} {state.error.includes('sign in') && <a className="text-link" href="/auth/login">Sign in</a>}</div>}
    <button className="button" type="submit" disabled={pending}>{pending ? 'Creating…' : 'Create project'}</button>
  </form>;
}
