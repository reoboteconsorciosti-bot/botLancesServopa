/**
 * POST /api/db/users
 *
 * Cria um novo usuário no banco PostgreSQL via Prisma.
 *
 * Segurança:
 *  - Roda exclusivamente no servidor (Next.js Route Handler) — o cliente
 *    nunca vê a DATABASE_URL nem o Prisma Client.
 *  - Senha é hashada com bcrypt (cost 12) antes de persistir. Nunca é
 *    armazenada em texto claro.
 *  - Validação de campos obrigatórios e tamanho mínimo de senha.
 *  - Email normalizado para lowercase antes de salvar (evita duplicatas
 *    case-insensitive: "João@email.com" == "joao@email.com").
 *  - Retorna apenas os campos seguros (nunca devolve o hash de senha).
 */

import { NextResponse } from 'next/server'
import bcrypt from 'bcryptjs'
import prisma from '@/lib/prisma'

const BCRYPT_ROUNDS = 12

export async function POST(request) {
  try {
    const body = await request.json()
    const { name, email, password, role } = body

    // --- Validação ---
    if (!name || typeof name !== 'string' || name.trim().length < 2) {
      return NextResponse.json(
        { error: 'Nome é obrigatório e deve ter pelo menos 2 caracteres.' },
        { status: 400 }
      )
    }

    if (!email || typeof email !== 'string' || !email.includes('@')) {
      return NextResponse.json(
        { error: 'E-mail inválido.' },
        { status: 400 }
      )
    }

    if (!password || typeof password !== 'string' || password.length < 6) {
      return NextResponse.json(
        { error: 'Senha deve ter pelo menos 6 caracteres.' },
        { status: 400 }
      )
    }

    const validRoles = ['admin', 'consultor']
    const normalizedRole = validRoles.includes(role) ? role : 'consultor'

    // --- Hash da senha (nunca salvar em texto claro) ---
    const passwordHash = await bcrypt.hash(password, BCRYPT_ROUNDS)

    // --- Persistência ---
    const user = await prisma.user.create({
      data: {
        name: name.trim(),
        email: email.toLowerCase().trim(),
        password: passwordHash,
        role: normalizedRole,
      },
      // Retorna apenas campos seguros — nunca expõe o hash
      select: {
        id: true,
        name: true,
        email: true,
        role: true,
        createdAt: true,
      },
    })

    return NextResponse.json({ ok: true, user }, { status: 201 })

  } catch (error) {
    // Erro de constraint única (email duplicado no Prisma/PostgreSQL)
    if (error.code === 'P2002') {
      return NextResponse.json(
        { error: 'Este e-mail já está cadastrado.' },
        { status: 409 }
      )
    }

    console.error('[POST /api/db/users] Erro inesperado:', error)
    return NextResponse.json(
      { error: 'Erro interno do servidor. Tente novamente.' },
      { status: 500 }
    )
  }
}

export async function GET() {
  try {
    const users = await prisma.user.findMany({
      orderBy: { name: 'asc' },
      select: {
        id: true,
        name: true,
        email: true,
        role: true,
        createdAt: true,
      },
    })
    return NextResponse.json(users)
  } catch (error) {
    console.error('[GET /api/db/users] Erro inesperado:', error)
    return NextResponse.json(
      { error: 'Erro ao listar usuários.' },
      { status: 500 }
    )
  }
}
