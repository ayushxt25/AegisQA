import { NextRequest, NextResponse } from 'next/server';
import { appOrigin, secureCookie } from '../../../lib/oidc';
import { deleteSession, sessionCookie } from '../../../lib/session';
export async function POST(request: NextRequest) {
  if (request.headers.get('origin') !== appOrigin()) return new NextResponse('Forbidden', { status: 403 });
  await deleteSession(request.cookies.get(sessionCookie)?.value);
  const response = NextResponse.redirect(new URL('/', appOrigin()), 303);
  response.cookies.set(sessionCookie, '', { httpOnly: true, secure: secureCookie(), sameSite: 'lax', path: '/', maxAge: 0 });
  response.headers.set('Cache-Control', 'no-store'); return response;
}
