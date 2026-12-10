import Link from 'next/link';
import { api, ApiError } from '../../../../lib/api';
import { PageHeader } from '../../../../components/ui';
import { MemberError, MemberList } from './member-list';

export default async function Members({ params }: { params: Promise<{ projectId: string }> }) {
  const { projectId } = await params;
  try {
    const [project, members] = await Promise.all([api.project(projectId), api.members(projectId)]);
    return <><div className="breadcrumb"><Link href="/projects">Projects</Link> / <Link href={`/projects/${projectId}`}>{project.name}</Link> / Members</div><PageHeader eyebrow="PROJECT WORKSPACE" title="Members" description="Project membership and revocation history."/><div className="panel"><MemberList members={members}/></div></>;
  } catch (error) {
    return <><PageHeader eyebrow="PROJECT WORKSPACE" title="Members" description="Project membership and revocation history."/><MemberError status={error instanceof ApiError ? error.status : undefined}/></>;
  }
}
