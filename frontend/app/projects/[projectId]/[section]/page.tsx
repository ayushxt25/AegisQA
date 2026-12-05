import Link from 'next/link';
import { notFound } from 'next/navigation';
import { api } from '../../../../lib/api';
import { Badge, Empty, LoadError, PageHeader, Pager } from '../../../../components/ui';
const labels: Record<string,string> = { targets: 'Targets', 'test-definitions': 'Test definitions', executions: 'Executions', findings: 'Findings' };
export default async function Section({ params, searchParams }: { params: Promise<{projectId:string;section:string}>; searchParams: Promise<{cursor?:string}> }) {
  const {projectId,section} = await params; const {cursor} = await searchParams; if (!Object.hasOwn(labels, section)) notFound();
  try {
    const project = await api.project(projectId);
    const base = `/projects/${projectId}`;
    let content: React.ReactNode; let next: string | null;
    if (section === 'targets') { const page = await api.targets(projectId,cursor); next=page.next_cursor; content=page.items.map(item => <div className="row" key={item.id}><div><div className="row-title">{item.name}</div><div className="row-sub">{item.latest_version?.origin ?? 'No version'} {item.latest_version ? `· v${item.latest_version.version}` : ''}</div></div><Badge value={item.latest_version?.approval_state ?? item.status}/></div>); }
    else if (section === 'test-definitions') { const page=await api.definitions(projectId,cursor); next=page.next_cursor; content=page.items.map(item => <div className="row" key={item.id}><div><div className="row-title">{item.name}</div><div className="row-sub">Created {new Date(item.created_at).toLocaleDateString()}</div></div><Badge value={item.status}/></div>); }
    else if (section === 'executions') { const page=await api.executions(projectId,cursor); next=page.next_cursor; content=page.items.map(item => <div className="row" key={item.id}><div><div className="row-title mono">{item.id}</div><div className="row-sub">{item.attempt ? `Attempt ${item.attempt.attempt_number} · ${item.attempt.status}${item.attempt.terminal_outcome ? ` · ${item.attempt.terminal_outcome}` : ''}` : 'No attempt'}{item.retry_of_execution_job_id ? ` · retry of ${item.retry_of_execution_job_id}` : ''}</div></div><Badge value={item.status}/></div>); }
    else { const page=await api.findings(projectId,cursor); next=page.next_cursor; content=page.items.map(item => <Link className="row row-link" key={item.execution_attempt_id} href={`${base}/evidence/${item.execution_job_id}/${item.execution_attempt_id}`}><div><div className="row-title">{item.finding.category.replaceAll('_',' ')}</div><div className="row-sub">{item.finding.confidence} · execution {item.execution_job_id} · View evidence →</div></div><Badge value={item.execution_status}/></Link>); }
    const rows = content as React.ReactNode[];
    return <><div className="breadcrumb"><Link href="/projects">Projects</Link> / <Link href={base}>{project.name}</Link> / {labels[section]}</div><PageHeader eyebrow="PROJECT WORKSPACE" title={labels[section]} description={`Explore ${labels[section].toLowerCase()} in ${project.name}.`}/><nav className="tabs" aria-label="Project navigation">{Object.entries(labels).map(([key,label]) => <Link key={key} href={`${base}/${key}`} aria-current={key===section?'page':undefined}>{label}</Link>)}</nav><div className="panel">{rows.length ? rows : <Empty title={`No ${labels[section].toLowerCase()} found`} description="Items available to this project will appear here."/>}</div><Pager cursor={next}/></>;
  } catch(error) { return <><PageHeader eyebrow="PROJECT WORKSPACE" title={labels[section]} description="Project resources and results."/><LoadError error={error}/></>; }
}
