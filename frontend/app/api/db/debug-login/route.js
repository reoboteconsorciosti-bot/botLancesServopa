/**
 * GET /api/db/debug-login
 * ROTA TEMPORÁRIA DE DIAGNÓSTICO — remova após debug!
 * Verifica se o usuário existe no banco e se o bcrypt está funcionando.
 */
import { NextResponse } from 'next/server'
import bcrypt from 'bcryptjs'
import prisma from '@/lib/prisma'

export async function GET(request) {
  const { searchParams } = new URL(request.url)
  const email = searchParams.get('email') || 'admin@servopa.com'
  const password = searchParams.get('password') || 'Admin@1234'

  try {
    const user = await prisma.user.findUnique({
      where: { email: email.toLowerCase().trim() },
      select: { id: true, name: true, email: true, password: true, role: true },
    })

    if (!user) {
      return NextResponse.json({ found: false, message: `Usuário "${email}" NÃO encontrado no banco.` })
    }

    const valid = await bcrypt.compare(password, user.password)

    return NextResponse.json({
      found: true,
      passwordValid: valid,
      user: { id: user.id, name: user.name, email: user.email, role: user.role },
      hashPreview: user.password.substring(0, 20) + '...',
    })
  } catch (e) {
    return NextResponse.json({ error: e.message }, { status: 500 })
  }
}
