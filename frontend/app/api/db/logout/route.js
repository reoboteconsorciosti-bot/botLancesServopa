/**
 * POST /api/db/logout
 *
 * Destrói o cookie de sessão JWT.
 */

import { NextResponse } from 'next/server'
import { destroySession } from '@/lib/session'

export async function POST() {
  await destroySession()
  return NextResponse.json({ ok: true })
}
