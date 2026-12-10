import Link from 'next/link';
import { PageHeader } from '../../../components/ui';
import { ProjectForm } from './project-form';

export default function NewProject() {
  return <><div className="breadcrumb"><Link href="/projects">Projects</Link> / Create project</div><PageHeader eyebrow="WORKSPACE / PROJECTS" title="Create project" description="Create a workspace for your targets, test definitions and results."/><div className="panel"><ProjectForm /></div></>;
}
