/**
 * Rota dinâmica para manipulação individual de usuários no Prisma.
 *
 * Suporta:
 *   - DELETE /api/db/users/[id] -> Deleta o usuário.
 *   - PATCH  /api/db/users/[id] -> Atualiza a senha.
 */

import { NextResponse } from 'next/server'
import bcrypt from 'bcryptjs'
import prisma from '@/lib/prisma'

const BCRYPT_ROUNDS = 12

// DELETE /api/db/users/[id]
export async function DELETE(request, { params }) {
  try {
    const id = parseInt((await params).id, 10)

    if (isNaN(id)) {
      return NextResponse.json({ error: 'ID inválido.' }, { status: 400 })
    }

    // Exclui o usuário do banco
    await prisma.user.delete({
      where: { id },
    })

    return NextResponse.json({ ok: true })
  } catch (error) {
    console.error('[DELETE /api/db/users/[id]] Erro:', error)
    return NextResponse.json(
      { error: 'Não foi possível deletar o usuário.' },
      { status: 500 }
    )
  }
}

// PATCH /api/db/users/[id] (Resetar senha)
export async function PATCH(request, { params }) {
  try {
    const id = parseInt((await params).id, 10)
    const body = await request.json()
    const { password } = body

    if (isNaN(id)) {
      return NextResponse.json({ error: 'ID inválido.' }, { status: 400 })
    }

    if (!password || typeof password !== 'string' || password.length < 6) {
      return NextResponse.json(
        { error: 'A nova senha deve ter pelo menos 6 caracteres.' },
        { status: 400 }
      )
    }

    // Hash da nova senha
    const passwordHash = await bcrypt.hash(password, BCRYPT_ROUNDS)

    // Atualiza a senha no banco
    const user = await prisma.user.update({
      where: { id },
      data: { password: passwordHash },
      select: {
        id: true,
        name: true,
        email: true,
        role: true,
      },
    })

    return NextResponse.json({ ok: true, user })
  } catch (error) {
    console.error('[PATCH /api/db/users/[id]] Erro:', error)
    return NextResponse.json(
      { error: 'Não foi possível resetar a senha.' },
      { status: 500 }
    )
  }
}
