/**
 * POST /api/db/login
 *
 * Autentica um usuário contra o banco PostgreSQL (Prisma).
 * Após autenticação Prisma bem-sucedida, faz também o login no FastAPI
 * para obter o cookie de sessão Starlette — necessário para que todas as
 * rotas da automação (/api/processos, /api/consultores, etc.) funcionem.
 *
 * Resultado: o browser recebe DOIS cookies:
 *   1. servopa_session (JWT HttpOnly) — auth Prisma
 *   2. session           (Starlette)  — auth FastAPI
 */

import { NextResponse } from 'next/server'
import bcrypt from 'bcryptjs'
import prisma from '@/lib/prisma'
import { createSession } from '@/lib/session'

export async function POST(request) {
  try {
    const body = await request.json()
    const { email, password } = body

    if (!email || !password) {
      return NextResponse.json(
        { error: 'E-mail e senha são obrigatórios.' },
        { status: 400 }
      )
    }

    // ── 1. Valida credenciais no Prisma/PostgreSQL ──────────────────────────
    const user = await prisma.user.findUnique({
      where: { email: email.toLowerCase().trim() },
      select: { id: true, name: true, email: true, password: true, role: true },
    })

    // Dummy hash para prevenir timing attack quando o usuário não existe
    const DUMMY_HASH = '$2b$12$aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.'
    const passwordToCheck = user?.password ?? DUMMY_HASH
    const valid = await bcrypt.compare(password, passwordToCheck)

    if (!user || !valid) {
      return NextResponse.json(
        { error: 'Usuário ou senha inválidos.' },
        { status: 401 }
      )
    }

    // ── 2. Bridge: login no FastAPI para obter cookie de sessão Starlette ───
    // O FastAPI controla processos, arquivos e logs — precisa da sua própria sessão.
    // Usamos as credenciais do admin bootstrap configuradas em .env.local.
    const fastapiBase = process.env.FASTAPI_BASE_URL || 'http://localhost:8000'
    const fastapiUsername = process.env.FASTAPI_ADMIN_USERNAME || 'admin'
    const fastapiPassword = process.env.FASTAPI_ADMIN_PASSWORD || ''

    let fastapiSessionCookies = []
    try {
      const fastapiRes = await fetch(`${fastapiBase}/api/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: fastapiUsername, password: fastapiPassword }),
      })
      if (fastapiRes.ok) {
        // Coleta TODOS os cookies Set-Cookie que o FastAPI enviou
        const raw = fastapiRes.headers.get('set-cookie')
        if (raw) fastapiSessionCookies = [raw]
        // Node 18+ suporta getSetCookie()
        if (fastapiRes.headers.getSetCookie) {
          fastapiSessionCookies = fastapiRes.headers.getSetCookie()
        }
      }
    } catch (bridgeErr) {
      // Bridge falhou (FastAPI offline?) — login Prisma ainda funciona,
      // mas rotas de automação vão retornar 401 até o FastAPI estar disponível.
      console.warn('[login] Bridge FastAPI falhou:', bridgeErr.message)
    }

    // ── 3. Cria sessão JWT Prisma (cookie HttpOnly) ─────────────────────────
    await createSession({
      id: user.id,
      name: user.name,
      email: user.email,
      role: user.role,
    })

    // ── 4. Monta resposta com AMBOS os cookies ──────────────────────────────
    const response = NextResponse.json({
      ok: true,
      user: { id: user.id, name: user.name, email: user.email, role: user.role },
    })

    // Repassa os cookies de sessão do FastAPI para o browser
    for (const cookieStr of fastapiSessionCookies) {
      response.headers.append('Set-Cookie', cookieStr)
    }

    return response

  } catch (error) {
    console.error('[POST /api/db/login]', error)
    return NextResponse.json(
      { error: 'Erro interno. Tente novamente.' },
      { status: 500 }
    )
  }
}
