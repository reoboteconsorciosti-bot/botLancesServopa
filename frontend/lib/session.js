/**
 * Utilitários de sessão JWT para o painel Next.js (Prisma auth).
 *
 * Usa `jose` (Web Crypto API nativa — compatível com Next.js Edge/Node).
 * O token é assinado com HS256 e armazenado em um cookie HttpOnly, SameSite=Lax.
 *
 * NEXT_PUBLIC_JWT_SECRET deve ter pelo menos 32 caracteres aleatórios.
 * Gere com: node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"
 */

import { SignJWT, jwtVerify } from 'jose'
import { cookies } from 'next/headers'

const COOKIE_NAME = 'servopa_session'
const MAX_AGE_SECONDS = 60 * 60 * 8 // 8 horas

function getSecret() {
  const secret = process.env.JWT_SECRET
  if (!secret || secret.length < 32) {
    throw new Error('JWT_SECRET ausente ou muito curto (mínimo 32 caracteres). Configure no .env.')
  }
  return new TextEncoder().encode(secret)
}

/** Cria um JWT assinado com os dados do usuário e seta o cookie. */
export async function createSession(user) {
  const secret = getSecret()
  const token = await new SignJWT({
    id: user.id,
    name: user.name,
    email: user.email,
    role: user.role,
  })
    .setProtectedHeader({ alg: 'HS256' })
    .setIssuedAt()
    .setExpirationTime(`${MAX_AGE_SECONDS}s`)
    .sign(secret)

  const cookieStore = await cookies()
  cookieStore.set(COOKIE_NAME, token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === 'production',
    sameSite: 'lax',
    maxAge: MAX_AGE_SECONDS,
    path: '/',
  })
}

/** Lê e verifica o JWT do cookie. Retorna o payload ou null se inválido/ausente. */
export async function getSession() {
  const cookieStore = await cookies()
  const token = cookieStore.get(COOKIE_NAME)?.value
  if (!token) return null
  try {
    const { payload } = await jwtVerify(token, getSecret())
    return payload // { id, name, email, role, iat, exp }
  } catch {
    return null // token expirado ou inválido
  }
}

/** Remove o cookie de sessão (logout). */
export async function destroySession() {
  const cookieStore = await cookies()
  cookieStore.delete(COOKIE_NAME)
}
