import React from 'react';
import type { Member } from '../../../../lib/contracts';

export function MemberList({ members }: { members: Member[] }) {
  if (!members.length) return <div className="empty"><strong>No memberships found</strong>Memberships will appear here.</div>;
  return <>{members.map(member => <div className="row" key={member.id}><div><div className="row-title mono">{member.user_id}</div><div className="row-sub">Role: {member.role}</div></div><span className="badge">{member.revoked_at ? 'Revoked' : 'Active'}</span></div>)}</>;
}

export function MemberError({ status }: { status?: number }) {
  const message = status === 401 ? 'Your session has expired. Please sign in again.' : status === 403 ? 'Only project administrators can view members.' : status === 404 ? 'Project not found or access is unavailable.' : 'Unable to load members. Please try again.';
  return <div className="panel empty" role="alert"><strong>Members unavailable</strong>{message}{status === 401 && <div><a className="button" href="/auth/login">Sign in</a></div>}</div>;
}
