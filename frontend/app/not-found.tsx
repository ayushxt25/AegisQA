import Link from 'next/link';
export default function NotFound() { return <div className="panel"><div className="empty"><strong>Page not found</strong><Link className="text-link" href="/projects">Return to projects</Link></div></div>; }
