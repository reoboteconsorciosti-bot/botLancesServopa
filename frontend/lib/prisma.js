/**
 * Singleton do Prisma Client para Next.js.
 *
 * Em desenvolvimento, o hot-reload do Next.js pode criar múltiplas instâncias
 * do PrismaClient, o que esgota o pool de conexões do banco.
 * O padrão abaixo reutiliza a mesma instância entre reloads via `global`.
 */

import { PrismaClient } from '@prisma/client'

const globalForPrisma = globalThis

const prisma = globalForPrisma.prisma ?? new PrismaClient({
  log: process.env.NODE_ENV === 'development' ? ['query', 'error', 'warn'] : ['error'],
})

if (process.env.NODE_ENV !== 'production') {
  globalForPrisma.prisma = prisma
}

export default prisma
