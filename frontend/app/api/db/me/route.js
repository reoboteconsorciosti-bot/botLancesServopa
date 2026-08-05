/**
 * GET /api/db/me
 *
 * Retorna os dados do usuário logado a partir do cookie JWT.
 * Também verifica se a sessão FastAPI está ativa e, se não estiver,
 * faz o bridge automático para re-estabelecer a sessão.
 */

import { NextResponse } from 'next/server'
import { getSession } from '@/lib/session'

export async function GET(request) {
  const session = await getSession()

  if (!session) {
    return NextResponse.json({ authenticated: false })
  }

  // ── Verifica se o FastAPI também tem sessão ativa ─────────────────────────
  // Repassa os cookies do browser para o FastAPI verificar
  const incomingCookies = request.headers.get('cookie') || ''
  const fastapiBase = process.env.FASTAPI_BASE_URL || 'http://localhost:8000'

  let fastapiSessionCookies = []
  let fastapiSessionOk = false

  try {
    const checkRes = await fetch(`${fastapiBase}/api/me`, {
      headers: { Cookie: incomingCookies },
    })
    fastapiSessionOk = checkRes.ok
  } catch {
    // FastAPI offline — ignora
  }

  // Se o FastAPI não reconheceu a sessão, re-faz o bridge automaticamente
  if (!fastapiSessionOk) {
    const fastapiUsername = process.env.FASTAPI_ADMIN_USERNAME || 'admin'
    const fastapiPassword = process.env.FASTAPI_ADMIN_PASSWORD || ''

    try {
      const loginRes = await fetch(`${fastapiBase}/api/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: fastapiUsername, password: fastapiPassword }),
      })
      if (loginRes.ok) {
        if (loginRes.headers.getSetCookie) {
          fastapiSessionCookies = loginRes.headers.getSetCookie()
        } else {
          const raw = loginRes.headers.get('set-cookie')
          if (raw) fastapiSessionCookies = [raw]
        }
      }
    } catch {
      // Bridge falhou
    }
  }

  const response = NextResponse.json({
    authenticated: true,
    user: {
      id: session.id,
      name: session.name,
      email: session.email,
      role: session.role,
    },
  })

  // Repassa os novos cookies FastAPI para o browser (se bridge aconteceu)
  for (const cookieStr of fastapiSessionCookies) {
    response.headers.append('Set-Cookie', cookieStr)
  }

  return response
}
